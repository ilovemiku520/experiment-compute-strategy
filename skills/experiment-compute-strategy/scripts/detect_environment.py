#!/usr/bin/env python3
"""Local, read-only experiment inventory and conditional planning. Python 3.10+.

Run with the target interpreter and -I -S -B. Uses OS queries
and local files. No model imports, benchmarks, uploads or cloud account access.
"""
from __future__ import annotations

import argparse
import csv
import ctypes
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import site
import subprocess
import sys
from importlib import metadata


def read_text(path, limit=16384):
    try:
        with path.open("rb") as handle:
            return handle.read(limit).decode("utf-8", "replace")
    except OSError:
        return ""


def label(value):
    if not isinstance(value, str):
        return None
    return " ".join(value.split())[:120] or None


def number(value):
    text = str(value).strip()
    return int(text) if re.fullmatch(r"[0-9]{1,20}", text) else None


def query(binary, *args):
    """Only call known absolute system utilities. Discard stderr and failures."""
    try:
        if not binary.is_absolute() or not binary.is_file():
            return ""
        result = subprocess.run(
            [str(binary), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, timeout=10, check=True, cwd=binary.parent,
        )
        return result.stdout.decode("utf-8-sig", "replace").strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def json_object(text):
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except (ValueError, RecursionError):
        return {}


def rows(value):
    if isinstance(value, dict):
        return [value]
    return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


# Query fields explicitly. AdapterRAM is a uint32 and can truncate modern VRAM.
WINDOWS_QUERY = r"""
$ErrorActionPreference = 'SilentlyContinue'
$env:PSModulePath = "$PSHOME\Modules"
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$failed = [Collections.Generic.List[string]]::new()
function Read-InventoryClass($className, $filter) {
    $options = @{ClassName=$className; ErrorAction='Stop'}
    if ($filter) { $options.Filter = $filter }
    try { Get-CimInstance @options } catch { $failed.Add($className) }
}
$cpu = Read-InventoryClass Win32_Processor | Select-Object -First 1
$os = Read-InventoryClass Win32_OperatingSystem
$video = @(Read-InventoryClass Win32_VideoController |
    Select-Object Name, DriverVersion, Status)
$compute = @(Read-InventoryClass Win32_PnPEntity "Present=True" |
    Where-Object { $_.PNPClass -in 'ComputeAccelerator','NeuralProcessor' -or
        $_.Name -match '\bNPU\b|Neural Processing Unit|Intel\(R\) AI Boost|AMD IPU Device' } |
    Select-Object Name, Status)
@{cpu=$cpu.Name; ram=$os.TotalVisibleMemorySize; free=$os.FreePhysicalMemory;
  video=$video; compute=$compute; failed=$failed.ToArray()} | ConvertTo-Json -Depth 4 -Compress
"""


def windows_system_dir():
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetSystemDirectoryW(buf, len(buf))
    return Path(buf.value) if 0 < n < len(buf) else None


def windows_inventory(system_dir):
    text = query(system_dir / "WindowsPowerShell/v1.0/powershell.exe",
                 "-NoLogo", "-NonInteractive", "-NoProfile", "-Command", WINDOWS_QUERY)
    data = json_object(text)
    devices, notes = [], []
    if not data:
        notes.append("Windows CIM unavailable. CPU model, RAM and adapters are unconfirmed.")
    for source in ("Win32_Processor", "Win32_OperatingSystem", "Win32_VideoController", "Win32_PnPEntity"):
        if isinstance(data.get("failed"), list) and source in data["failed"]:
            notes.append(f"{source} query failed. Its inventory is incomplete.")
    for field, kind in (("video", "display"), ("compute", "compute")):
        for item in rows(data.get(field)):
            name = label(item.get("Name"))
            if not name or re.search(r"virtual display|remote display|basic display|mirror driver", name, re.I):
                continue
            if item.get("Status") not in ("OK", None):
                notes.append("A Windows adapter did not report OK and was excluded.")
                continue
            devices.append(dict(name=name, kind=kind, source="CIM",
                                driver=label(item.get("DriverVersion"))))
    result = dict(cpu_model=label(data.get("cpu")), accelerators=devices, notes=notes)
    for key, field in (("ram_total_bytes", "ram"), ("ram_available_bytes", "free")):
        size = number(data.get(field))
        result[key] = size * 1024 if size is not None else None
    return result


def mac_inventory():
    def sysctl(key):
        return query(Path("/usr/sbin/sysctl"), "-n", key)

    devices, notes = [], []
    data = json_object(query(Path("/usr/sbin/system_profiler"),
                             "SPDisplaysDataType", "-json", "-detailLevel", "mini"))
    for item in rows(data.get("SPDisplaysDataType")):
        name = label(item.get("sppci_model")) or label(item.get("_name"))
        if name:
            devices.append(dict(name=name, kind="display", source="system_profiler",
                                reported_memory=label(item.get("spdisplays_vram")),
                                shared_memory=label(item.get("spdisplays_vram_shared"))))
    if not devices:
        notes.append("No display metadata available from system_profiler.")
    chip = label(sysctl("machdep.cpu.brand_string"))
    if sysctl("hw.optional.arm64") == "1" or (chip or "").startswith("Apple "):
        notes.append("Apple silicon uses unified memory. Check the target backend and host pressure.")
    return dict(cpu_model=chip, ram_total_bytes=number(sysctl("hw.memsize")),
                accelerators=devices, notes=notes)


def nvidia_snapshot(binary):
    raw = query(binary, "--query-gpu=name,memory.total,memory.free,driver_version",
                "--format=csv,noheader,nounits")
    result = []
    try:
        records = list(csv.reader(io.StringIO(raw), skipinitialspace=True, strict=True))
    except csv.Error:
        return []
    for row in records:
        if len(row) != 4 or not label(row[0]):
            continue
        result.append(dict(name=label(row[0]), total_mib=number(row[1]),
                           free_mib=number(row[2]), driver=label(row[3])))
    return result


def linux_read(path):
    return read_text(path, 65536).replace("\r\n", "\n").strip()


def linux_limits(root):
    """Current cgroup first, then visible ancestors from nearest to farthest."""
    group = re.search(r"^0::(/[^\n]*)$", linux_read(root / "proc/self/cgroup"), re.M)
    if not group:
        return {}
    parts = group[1].strip("/").split("/") if group[1] != "/" else []
    if any(p in ("", ".", "..") or "\0" in p for p in parts):
        return {}
    base = root / "sys/fs/cgroup"
    path = base.joinpath(*parts)
    if path.parts != (*base.parts, *parts):
        return {}
    levels = []
    while True:
        row = {}
        cpu = re.fullmatch(r"(max|[1-9][0-9]{0,19})\s+([1-9][0-9]{0,19})", linux_read(path / "cpu.max"))
        if cpu:
            row["cpu_quota_us"] = "max" if cpu[1] == "max" else int(cpu[1])
            row["cpu_period_us"] = int(cpu[2])
        for attr in ("max", "current"):
            value = linux_read(path / ("memory." + attr))
            if attr == "max" and value == "max":
                row["memory_max_bytes"] = "max"
            elif re.fullmatch(r"[0-9]{1,20}", value):
                row[f"memory_{attr}_bytes"] = int(value)
        levels.append(row)
        if path == base:
            break
        path = path.parent
    limits = levels[0]
    ancestors = [row for row in levels[1:] if row]
    if ancestors:
        limits["ancestors"] = ancestors
    return limits


def linux_accelerators(sysfs):
    """Count sysfs aliases once, even for devices without accessible device nodes."""
    vendors = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
    kinds = {"03": "display", "12": "accelerator"}
    devices = {}
    for directory, pattern, kind in (("class/accel", r"accel[0-9]+", "accelerator"),
                                     ("class/drm", r"(card|renderD)[0-9]+", "display"),
                                     ("bus/pci/devices", r".+", None)):
        try:
            paths = sorted((sysfs / directory).iterdir())
        except OSError:
            continue
        for path in paths:
            if not re.fullmatch(pattern, path.name):
                continue
            try:
                dev = (path / "device" if kind else path).resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if dev in devices or not dev.is_relative_to(sysfs):
                continue
            code = linux_read(dev / "class").lower()
            detected = kinds.get(code[2:4]) if re.fullmatch(r"0x[0-9a-f]{6}", code) else None
            if not (detected or kind):
                continue
            vendor = linux_read(dev / "vendor").lower()
            product = linux_read(dev / "device").lower()
            name = linux_read(dev / "product_name").split("\n")[0][:128]
            if not name and all(re.fullmatch(r"0x[0-9a-f]{4}", s) for s in (vendor, product)):
                name = f"{vendors.get(vendor, 'PCI')} {vendor[2:]}:{product[2:]}"
            item = {"name": name or "Unknown device", "kind": detected or kind,
                    "source": "sysfs/" + directory}
            driver = re.search(r"^DRIVER=([\w.-]{1,64})$", linux_read(dev / "uevent"), re.M)
            if driver:
                item["driver"] = driver[1]
            vram = linux_read(dev / "mem_info_vram_total")
            if re.fullmatch(r"[0-9]{1,20}", vram):
                item["memory_total_bytes"] = int(vram)
            devices[dev] = item
    return list(devices.values())


def linux_inventory(root=Path("/")):
    cpu = re.search(r"^(?:model name|Processor|cpu)[ \t]*:[ \t]*([^\n]+)",
                    linux_read(root / "proc/cpuinfo"), re.M)
    mem = dict(re.findall(r"^(MemTotal|MemAvailable):[ \t]+([0-9]{1,20}) kB$",
                          linux_read(root / "proc/meminfo"), re.M))
    limits = linux_limits(root)
    devices = linux_accelerators(root / "sys")
    notes = ["MemAvailable is a system estimate. Cgroup limits and usage are reported separately.",
             "Sysfs inventory includes display devices. Runtime access and compute support are untested."]
    if not limits:
        notes.append("No cgroup v2 readings found at the standard mount. Other limits may apply.")
    else:
        notes.append("Only visible cgroup v2 levels are reported. Parent limits can constrain child groups.")
    return {"cpu_model": cpu[1].strip()[:160] if cpu else None,
            "ram_total_bytes": int(mem["MemTotal"]) * 1024 if "MemTotal" in mem else None,
            "ram_available_bytes": int(mem["MemAvailable"]) * 1024 if "MemAvailable" in mem else None,
            "accelerators": devices, "limits": limits, "notes": notes}


PACKAGES = (
    "numpy", "pandas", "polars", "scipy", "scikit-learn", "pyarrow", "torch",
    "torchvision", "tensorflow", "tensorflow-cpu", "tensorflow-metal", "jax",
    "jaxlib", "transformers", "accelerate", "datasets", "tokenizers", "vllm",
    "mlx", "llama-cpp-python", "onnxruntime", "onnxruntime-gpu",
    "onnxruntime-directml", "openvino", "torch-directml", "torch-npu",
    "nvidia-cuda-runtime-cu12", "nvidia-cuda-runtime-cu13", "triton",
)


def metadata_paths():
    # Before Python 3.14, -S can leave sys.prefix pointing to the base Python.
    here = Path(sys.executable).parent
    for prefix in (here, here.parent):
        cfg = prefix / "pyvenv.cfg"
        if cfg.is_file():
            paths = site.getsitepackages([str(prefix)])
            if re.search(r"(?im)^include-system-site-packages\s*=\s*true\s*$", read_text(cfg)):
                paths.extend(site.getsitepackages([sys.base_prefix]))
            return paths
    return site.getsitepackages()


def software(paths):
    versions, build, skipped = {}, {}, []
    for name in PACKAGES:
        try:
            dist = next(metadata.distributions(name=name, path=paths), None)
            if dist is None:
                continue
            version = dist.version
            if not version or not re.fullmatch(r"[0-9][\w.+!-]{0,79}", version):
                skipped.append(name)
                continue
            versions[name] = version
            if name == "torch":
                # Read literals, never execute installed package code.
                source = read_text(Path(dist.locate_file("torch/version.py")))
                for key in ("__version__", "cuda", "hip", "xpu"):
                    match = re.search(
                        rf"""(?m)^{key}(?::[^=\n]*)?\s*=\s*['"]([0-9][\w.+!-]*)['"]""", source)
                    if match:
                        build[key.strip("_")] = match[1][:80]
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            skipped.append(name)
    return dict(python=platform.python_version(), implementation=platform.python_implementation(),
                packages=versions, unreadable=skipped, torch_build=build)


def disk_space(workdir):
    if workdir is None:
        return None
    try:
        if os.name == "nt":
            path = Path(os.path.abspath(workdir))
            # Avoid UNC paths, device namespaces and mapped network drives.
            if path.drive.startswith("\\") or not path.drive:
                return None
            if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) not in (2, 3, 6):
                return None
        return shutil.disk_usage(workdir).free
    except (OSError, ValueError, OverflowError):
        return None


def inventory(workdir):
    system = platform.system()
    hardware = dict(cpu_model=None, logical_cpus=os.cpu_count(), ram_total_bytes=None,
                    ram_available_bytes=None, limits={}, accelerators=[], notes=[])
    tools = []
    if system == "Windows":
        directory = windows_system_dir()
        if directory:
            hardware.update(windows_inventory(directory))
            tools.append(directory / "nvidia-smi.exe")
        # CSIDL_PROGRAM_FILES from Windows, independent of the working directory.
        folder = ctypes.create_unicode_buffer(260)
        try:
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x26, None, 0, folder) == 0:
                tools.append(Path(folder.value) / "NVIDIA Corporation/NVSMI/nvidia-smi.exe")
        except (OSError, AttributeError):
            hardware["notes"].append("Secondary NVIDIA tool location unavailable.")
    elif system == "Darwin":
        hardware.update(mac_inventory())
    elif system == "Linux":
        hardware.update(linux_inventory())
        tools.extend([Path("/usr/bin/nvidia-smi"), Path("/usr/lib/wsl/lib/nvidia-smi")])
    else:
        hardware["notes"].append("No native adapter probe for this operating system.")
    hardware["nvidia_smi"] = []
    for tool in tools:
        if tool.is_absolute() and os.path.isfile(tool):
            hardware["nvidia_smi"] = nvidia_snapshot(tool)
            if hardware["nvidia_smi"]:
                break
            hardware["notes"].append("An NVIDIA query failed or returned no usable rows.")
    if hasattr(os, "sched_getaffinity"):
        try:
            hardware["limits"]["affinity_cpus"] = len(os.sched_getaffinity(0))
        except OSError:
            pass
    flags = ("CUDA_VISIBLE_DEVICES", "NVIDIA_VISIBLE_DEVICES", "HIP_VISIBLE_DEVICES",
             "ROCR_VISIBLE_DEVICES", "ZE_AFFINITY_MASK", "ONEAPI_DEVICE_SELECTOR",
             "SLURM_JOB_ID", "PBS_JOBID", "KUBERNETES_SERVICE_HOST")
    hardware["limits"]["visibility_or_scheduler_hints"] = [k for k in flags if k in os.environ]
    hardware["disk_free_bytes"] = disk_space(workdir)
    if hardware["disk_free_bytes"] is None:
        hardware["notes"].append("Disk inspection skipped or selected filesystem unavailable.")
    release = re.match(r"[0-9]+(?:\.[0-9]+)*", platform.release())
    return dict(os=system, release=release[0] if release else None, architecture=platform.machine(),
                hardware=hardware, software=software(metadata_paths()))


# These are conditional strategies, not a price list or cloud permissions.
METERS = {
    "allocated": "Stage inputs first. Reuse loads across compatible trials unless measuring cold starts. Verify release and residual charges.",
    "active": "Identify billed startup, execution and shutdown intervals. Test overlap against latency and paid duration. Check the warm floor.",
    "request": "Pack independent items within request limits. Record partial success and retry missing IDs only after reconciling usage.",
    "unit": "Measure priced inputs, outputs, cache operations or samples separately. Preserve intentional repeats. Check actual discounts.",
    "prepaid": "Stage before the usable window, schedule decisive comparisons first and export before eviction. Check refund terms.",
    "commitment": "Check eligibility and displaced work. Schedule within existing coverage where worthwhile and bound overage.",
    "quota": "Check shared usage, expiry and session limits. Reserve confirmation capacity and prevent unauthorized paid fallback.",
}

WORKLOADS = {
    "general": "Establish a reproducible baseline and measure a representative stage before scaling.",
    "prepare": "Stream the largest shard. Compare preprocessing near the data against moving it. Preserve IDs and split membership.",
    "train": "Include optimizer state, gradients and activations in the peak. Test a full step and restore. Hold effective batch and schedule fixed.",
    "infer": "Test long inputs and output limits, cache growth and batching. Compare cold and steady-state latency separately.",
    "evaluate": "Use paired inputs and stable IDs. Check that device or precision changes preserve the metric and sample coverage.",
}


def host_screen(hw, ram_peak_mib, scratch_mib):
    """Test reported free space only. Passing this filter is not proof of fit."""
    limits = hw["limits"]
    memory = [hw.get("ram_available_bytes")]
    for row in [limits, *limits.get("ancestors", [])]:
        cap, used = row.get("memory_max_bytes"), row.get("memory_current_bytes")
        if isinstance(cap, int):
            memory.append(max(0, cap - used) if isinstance(used, int) else None)

    def screen(readings, requested):
        if requested is None:
            return "unspecified"
        if any(v is not None and v <= requested * 1048576 for v in readings):
            return "insufficient-headroom"
        if None in readings:
            return "unknown"
        return "verify-in-runtime"

    return dict(ram=screen(memory, ram_peak_mib),
                scratch=screen([hw.get("disk_free_bytes")], scratch_mib))


def recommend(env, workload="general", billing=(), interruptible=False,
              local_only=False, gpu_peak_mib=None, ram_peak_mib=None, scratch_mib=None):
    hw, sw = env["hardware"], env["software"]
    limits = hw["limits"]
    cards = hw["nvidia_smi"]
    devices = hw["accelerators"]
    checks = [WORKLOADS[workload]]
    if limits.get("visibility_or_scheduler_hints"):
        checks.append("Resolve job-visible devices first. Host inventory may include hidden or unassigned resources.")
    if limits.get("ancestors") or "memory_max_bytes" in limits or "cpu_quota_us" in limits:
        checks.append("Check current and parent cgroup limits against CPU and RAM needs before sizing workers.")
    if not hw["ram_available_bytes"] or not hw["disk_free_bytes"]:
        checks.append("Confirm live RAM and working space before staging. Missing or zero readings give no headroom guarantee.")
    if sw["torch_build"].get("version", "").endswith("+cpu"):
        checks.append("The detected PyTorch build is CPU-only. Verify another compatible runtime before planning acceleration.")
    if devices or cards:
        route = "compare-local-devices"
        checks.append("Compare CPU and supported local accelerators on the same inputs. Verify actual placement, fallback, quality and peak memory.")
    else:
        route = "cpu-baseline"
        checks.append("No accelerator confirmed by these probes. Check target access and other backends before ruling one out.")
    if len(cards) > 1 or len(devices) > 1:
        checks.append("Compare independent trials per usable device with explicit sharding. Do not pool reported memory or add inventory sources.")
    if env["os"] == "Darwin" or any(d.get("shared_memory") for d in devices):
        checks.append("For shared or unified memory, reserve host headroom and account for each allocation once.")

    # Memory is a rejection filter only. Never combine cards or certify fit.
    screen = []
    if gpu_peak_mib is not None:
        for card in cards:
            free = card["free_mib"]
            if free is None:
                screen.append("unknown")
            elif free <= gpu_peak_mib:
                screen.append("insufficient-headroom")
            else:
                screen.append("verify-in-runtime")
        if not screen or "unknown" in screen:
            checks.append("Free dedicated memory is unknown for some or all targets. Verify memory inside the intended runtime.")
        if screen and all(s == "insufficient-headroom" for s in screen):
            route = "reconsider-device-memory"
            checks.append("No surveyed NVIDIA device has spare room above the supplied peak. Recheck later or test compatible sharding or offload.")
    elif cards:
        checks.append("Measure peak per replica, then compare with per-device free memory. Allow for concurrent allocations.")

    host = host_screen(hw, ram_peak_mib, scratch_mib)
    if "insufficient-headroom" in host.values():
        route = "revise-staging"
        checks.append("The requested RAM or scratch peak lacks headroom. Stream shards, reduce concurrent workers or change the approved working volume before dispatch.")

    meters = list(dict.fromkeys(billing))
    actions = {name: METERS[name] for name in meters}
    if route in ("revise-staging", "reconsider-device-memory"):
        if "prepaid" in meters or "allocated" in meters:
            checks.append("Resolve the footprint mismatch before the paid window. Stage a smaller validated shard and keep a resume manifest.")
        if "request" in meters or "unit" in meters:
            checks.append("Use bounded request buffers and persist completions incrementally to avoid replay after a local memory failure.")
    elif route == "compare-local-devices" and ("quota" in meters or "commitment" in meters):
        checks.append("Benchmark a compatible on-target trial before consuming shared coverage. Preserve scarce capacity for comparisons the target cannot resolve.")
    if interruptible:
        actions["interruptible"] = "Use resumable shards or tested durable checkpoints. Bound replay and requeue time. Verify interruption charges."
    if local_only:
        scope = "Stay on the target. Preserve offline and data boundaries. Report infeasible stages instead of transferring work."
    elif route == "revise-staging":
        scope = "Revise the host footprint before scheduling. Recheck available resources on the selected target."
    elif not meters:
        scope = "Compare feasible on-target options first. Verify any external billing classes, limits and permissions before choosing another environment."
    elif route == "reconsider-device-memory":
        scope = "Compare feasible on-target alternatives with an authorized larger device. Include setup, transfers, replay and release."
    elif route == "cpu-baseline":
        scope = "Use a CPU baseline where valid. Compare accelerator-dependent stages with permitted alternatives under the selected meters."
    else:
        scope = "Compare a complete on-target run with authorized alternatives under the selected meters, including contention, queues and transfers."
    if "allocated" in meters or "prepaid" in meters:
        checks.append("Prepare ready-to-run inputs on available unmetered resources where permitted. Avoid idling paid capacity during setup.")
    if "unit" in meters and workload == "infer":
        checks.append("Compare repeated-context and output charges with measured on-target inference time and cost, keeping model and decoding settings fixed.")
    return dict(workload=workload, local_only=local_only, first_check=route,
                scope=scope, checks=checks, billing_actions=actions,
                ram_peak_mib=ram_peak_mib, scratch_mib=scratch_mib, host_screen=host,
                gpu_peak_mib=gpu_peak_mib, nvidia_snapshot_screen=screen,
                status="Plan only. Inventory does not establish runtime support, billing terms or permission to run.")


def positive_mib(text):
    value = number(text)
    if not value:
        raise argparse.ArgumentTypeError("expected a positive integer in MiB")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    disk = parser.add_mutually_exclusive_group()
    disk.add_argument("--workdir", type=Path, default=Path("."),
                      help="Trusted local path for disk availability (default: current directory).")
    disk.add_argument("--skip-disk", action="store_true", help="Skip disk checks on network or uncertain paths.")
    parser.add_argument("--workload", choices=WORKLOADS, default="general")
    parser.add_argument("--billing", action="append", choices=METERS, default=[],
                        help="Repeat for combined charges. Omit when unknown or unmetered.")
    parser.add_argument("--interruptible", action="store_true", help="Add interruption and checkpoint checks.")
    parser.add_argument("--local-only", action="store_true", help="Keep the plan on the inspected target.")
    parser.add_argument("--gpu-peak-mib", type=positive_mib,
                        help="Expected per-replica peak for a single NVIDIA GPU, in MiB. Screens free memory only.")
    parser.add_argument("--ram-peak-mib", type=positive_mib, help="Additional host memory demand, in MiB.")
    parser.add_argument("--scratch-mib", type=positive_mib, help="Additional working space needed, in MiB.")
    args = parser.parse_args()
    env = inventory(None if args.skip_disk else args.workdir)
    plan = recommend(env, workload=args.workload, billing=args.billing,
                     interruptible=args.interruptible, local_only=args.local_only,
                     gpu_peak_mib=args.gpu_peak_mib, ram_peak_mib=args.ram_peak_mib,
                     scratch_mib=args.scratch_mib)
    print(json.dumps({"schema": 1, "environment": env, "plan": plan}, indent=2))


if __name__ == "__main__":
    main()
