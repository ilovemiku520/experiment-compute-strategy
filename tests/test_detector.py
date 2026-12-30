"""Offline tests for the packaged detector, with no live device or provider calls."""
import io
import json
import os
from pathlib import Path, PurePosixPath
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = (Path(__file__).resolve().parents[1] / "skills" / "experiment-compute-strategy"
          / "scripts" / "detect_environment.py")
probe = runpy.run_path(str(SCRIPT))
linux_inventory = probe["linux_inventory"]
functions = linux_inventory.__globals__


def example(cards=(), devices=(), limits=None):
    hw = dict(ram_available_bytes=2**30, disk_free_bytes=2**30, limits=limits or {},
              nvidia_smi=[{"free_mib": amount} for amount in cards], accelerators=list(devices))
    return {"os": "Linux", "hardware": hw, "software": {"torch_build": {}}}


class PlatformCases(unittest.TestCase):
    def test_windows_filters_unrelated_data(self):
        data = {"cpu": "Example processor", "ram": "256", "free": 128,
                "video": [{"Name": "Example graphics", "DriverVersion": "7.2", "AdapterRAM": 1},
                          {"Name": "Virtual Display Adapter"}, {"Name": "Disabled", "Status": "Error"}],
                "compute": {"Name": "Example NPU"}, "serial": "PRIVATE"}
        with patch.dict(functions, query=lambda *args: json.dumps(data)):
            info = probe["windows_inventory"](Path("/dummy"))
        self.assertEqual(info["ram_available_bytes"], 131072)
        self.assertEqual([d["name"] for d in info["accelerators"]], ["Example graphics", "Example NPU"])
        self.assertNotRegex(json.dumps(info), "PRIVATE|AdapterRAM|Disabled|Virtual Display")

    def test_apple_gpu_without_display_identifiers(self):
        def fake(binary, *args):
            if binary.name == "sysctl":
                return {"hw.memsize": "1073741824", "machdep.cpu.brand_string": "Apple Example",
                        "hw.optional.arm64": "1"}[args[-1]]
            return json.dumps({"SPDisplaysDataType": [
                {"sppci_model": "Apple Example", "spdisplays_ndrvs": [{"serial": "PRIVATE"}]},
                {"_name": "External GPU", "spdisplays_vram": "8 GB"}]})
        with patch.dict(functions, query=fake):
            result = probe["mac_inventory"]()
        self.assertEqual(len(result["accelerators"]), 2)
        self.assertNotIn("PRIVATE", json.dumps(result))
        self.assertIsNone(result["accelerators"][0]["reported_memory"])
        self.assertIn("unified", str(result["notes"]))

    def test_partial_cim_failure(self):
        reply = json.dumps({"cpu": "Sample CPU", "failed": ["Win32_VideoController"], "video": []})
        with patch.dict(functions, query=lambda *args: reply):
            info = probe["windows_inventory"](Path("/dummy"))
        self.assertIn("Win32_VideoController", str(info["notes"]))
        self.assertEqual(info["cpu_model"], "Sample CPU")

    def test_skip_disk(self):
        with patch("shutil.disk_usage") as disk:
            self.assertIsNone(probe["disk_space"](None))
            if os.name == "nt":
                self.assertIsNone(probe["disk_space"](Path("//example.invalid/share")))
            disk.assert_not_called()

    def test_missing_probes(self):
        with patch.dict(functions, query=lambda *args: "invalid input"):
            self.assertFalse(probe["windows_inventory"](Path("/dummy"))["accelerators"])
            self.assertFalse(probe["mac_inventory"]()["accelerators"])
            self.assertFalse(probe["nvidia_snapshot"](Path("/dummy")))
        with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("test", 1)):
            self.assertEqual(probe["query"](SCRIPT), "")
        with patch("subprocess.run") as run:
            self.assertEqual(probe["query"](Path("nvidia-smi")), "")
            run.assert_not_called()

    def test_nvidia_missing_and_csv_memory(self):
        sample = '"GPU, model example", 8192, 4096, 1.0\nGPU B, 4096, [N/A], 1.0\ninvalid\n'
        with patch.dict(functions, query=lambda *args: sample):
            data = probe["nvidia_snapshot"](Path("/dummy"))
        self.assertEqual([item["free_mib"] for item in data], [4096, None])
        self.assertEqual(data[0]["name"], "GPU, model example")

    def test_metadata_without_importing_a_package(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "torch").mkdir()
            (root / "torch/__init__.py").write_text("raise RuntimeError('do not import')", encoding="utf-8")
            (root / "torch/version.py").write_text(
                '__version__ = "2.1+cpu"\nraise RuntimeError("do not execute")', encoding="utf-8")
            (root / "torch-2.1.dist-info").mkdir()
            (root / "torch-2.1.dist-info/METADATA").write_text(
                "Name: torch\nVersion: 2.1\nAuthor: PRIVATE\n", encoding="utf-8")
            result = probe["software"]([folder])
            self.assertEqual(result["torch_build"], {"version": "2.1+cpu"})
            self.assertNotIn("PRIVATE", json.dumps(result))
            self.assertNotIn(folder, json.dumps(result))

    def test_venv_under_no_site(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "pyvenv.cfg").write_text("include-system-site-packages = false\n", encoding="utf-8")
            with patch.object(sys, "executable", str(root / "bin/python")):
                paths = probe["metadata_paths"]()
            self.assertTrue(paths)
            self.assertTrue(all(Path(path).is_relative_to(root) for path in paths))

    def test_restricted_host_redaction(self):
        with patch("platform.system", return_value="Unknown"), patch.dict(os.environ, {
                "CUDA_VISIBLE_DEVICES": "PRIVATE", "SLURM_JOB_ID": "PRIVATE"}), \
                patch.dict(functions, software=lambda paths: {}), \
                patch("shutil.disk_usage", side_effect=OSError("PRIVATE")):
            env = probe["inventory"](Path("PRIVATE"))
        self.assertIn("CUDA_VISIBLE_DEVICES", env["hardware"]["limits"]["visibility_or_scheduler_hints"])
        self.assertNotIn("PRIVATE", json.dumps(env))
        self.assertIsNone(env["hardware"]["disk_free_bytes"])


class PlanCases(unittest.TestCase):
    def test_all_meters_and_no_implicit_billing(self):
        cases = ["allocated", "active", "request", "unit", "prepaid", "commitment", "quota"]
        plan = probe["recommend"]
        self.assertFalse(plan(example())["billing_actions"])
        self.assertSetEqual(set(probe["METERS"]), set(cases))
        for meter in cases:
            with self.subTest(meter=meter):
                self.assertEqual(list(plan(example(), billing=[meter])["billing_actions"]), [meter])
        combined = plan(example(), billing=["allocated", "quota", "quota"], interruptible=True)
        self.assertEqual(list(combined["billing_actions"]), ["allocated", "quota", "interruptible"])

    def test_no_pooling_mixed_and_equal_memory(self):
        plan = probe["recommend"]
        result = plan(example([4096, 4096]), gpu_peak_mib=4096)
        self.assertEqual(result["first_check"], "reconsider-device-memory")
        self.assertEqual(result["nvidia_snapshot_screen"], ["insufficient-headroom"] * 2)
        other = plan(example([None, 4097]), gpu_peak_mib=4096)
        self.assertEqual(other["nvidia_snapshot_screen"], ["unknown", "verify-in-runtime"])

    def test_cgroup_and_storage_are_independent(self):
        limits = {"memory_max_bytes": "max",
                  "ancestors": [{"memory_max_bytes": 2097152, "memory_current_bytes": 1048576}]}
        env = example(limits=limits)
        plan = probe["recommend"](env, ram_peak_mib=1, scratch_mib=1, billing=["prepaid", "unit"])
        self.assertEqual(plan["host_screen"], {"ram": "insufficient-headroom", "scratch": "verify-in-runtime"})
        self.assertEqual(plan["first_check"], "revise-staging")
        self.assertIn("paid window", str(plan["checks"]))
        self.assertIn("request buffers", str(plan["checks"]))
        env["hardware"]["disk_free_bytes"] = None
        self.assertEqual(probe["recommend"](env, scratch_mib=1)["host_screen"]["scratch"], "unknown")

    def test_device_route_and_local_only(self):
        env = example(devices=[{"name": "NPU"}])
        env["software"]["torch_build"]["version"] = "2.1+cpu"
        result = probe["recommend"](env, workload="infer", billing=["unit"], local_only=True)
        self.assertEqual(result["first_check"], "compare-local-devices")
        self.assertIn("CPU-only", str(result["checks"]))
        self.assertIn("Stay on the target", result["scope"])
        self.assertEqual(probe["recommend"](example())["first_check"], "cpu-baseline")

    def test_cli_invalid_inputs_never_dispatch(self):
        for args in (["--billing", "invalid"], ["--scratch-mib", "-1"], ["--ram-peak-mib", "0"]):
            p = subprocess.run([sys.executable, "-I", "-S", "-B", str(SCRIPT), *args],
                               capture_output=True, timeout=15)
            self.assertEqual(p.returncode, 2)
            self.assertFalse(p.stdout)


def linux_fixture(files, links=None):
    """In-memory procfs and sysfs with aliases, including on Windows."""
    links = links or {}

    class Fixture(PurePosixPath):
        def open(self, mode):
            if mode != "rb" or str(self) not in files:
                raise OSError
            return io.BytesIO(files[str(self)].encode())

        def iterdir(self):
            prefix = str(self) + "/"
            return {self / k[len(prefix):].split("/")[0]
                    for k in (*files, *links) if k.startswith(prefix)}

        def resolve(self, strict=False):
            return Fixture(links.get(str(self), str(self)))

    return linux_inventory(Fixture("/"))


class LinuxCases(unittest.TestCase):
    def test_nested_limits(self):
        root = "/sys/fs/cgroup/"
        leaf = root + "private/job/"
        info = linux_fixture({
            "/proc/cpuinfo": "processor : 0\nmodel name\t: Synthetic CPU\nSerial: SECRET",
            "/proc/meminfo": "MemTotal:  256 kB\nMemAvailable: 128 kB\n",
            "/proc/self/cgroup": "4:devices:/other\n0::/private/job\n",
            leaf + "cpu.max": "max 100000", leaf + "memory.max": "max",
            leaf + "memory.current": "0", root + "private/cpu.max": "50000 100000",
            root + "private/memory.max": "8192", root + "private/memory.current": "20"})
        self.assertEqual(info["cpu_model"], "Synthetic CPU")
        self.assertEqual(info["ram_total_bytes"], 262144)
        self.assertEqual(info["ram_available_bytes"], 131072)
        self.assertEqual(info["limits"], {
            "cpu_quota_us": "max", "cpu_period_us": 100000, "memory_max_bytes": "max",
            "memory_current_bytes": 0, "ancestors": [{"cpu_quota_us": 50000,
            "cpu_period_us": 100000, "memory_max_bytes": 8192, "memory_current_bytes": 20}]})
        self.assertNotRegex(json.dumps(info), "SECRET|private")

    def test_inventory_aliases(self):
        bus = "/sys/bus/pci/devices/"
        dev = bus + "slot1"
        info = linux_fixture({
            dev + "/vendor": "0x1002", dev + "/device": "0x1234", dev + "/class": "0x030200",
            dev + "/uevent": "DRIVER=amdgpu\nPCI_SLOT_NAME=SECRET\n",
            dev + "/mem_info_vram_total": "65536", bus + "slot2/class": "0x120000",
            bus + "slot3/class": "0x020000", bus + "slot4/class": "0x030000",
            "/sys/devices/core/product_name": "Example NPU",
        }, {"/sys/class/drm/card0/device": dev, "/sys/class/drm/renderD128/device": dev,
            "/sys/class/drm/card0-HDMI-A-1/device": "/sys/devices/ignore",
            "/sys/class/accel/accel0/device": "/sys/devices/core"})
        devices = info["accelerators"]
        self.assertCountEqual([d["kind"] for d in devices], ["display", "display", "accelerator", "accelerator"])
        self.assertIn({"name": "AMD 1002:1234", "kind": "display", "driver": "amdgpu",
                       "memory_total_bytes": 65536, "source": "sysfs/class/drm"}, devices)
        self.assertIn("Example NPU", [d["name"] for d in devices])
        self.assertNotRegex(json.dumps(info), "SECRET|slot1")

    def test_absent_and_invalid(self):
        for data in ({}, {"/proc/self/cgroup": "0::/../bad", "/sys/fs/bad/memory.max": "64"},
                     {"/proc/self/cgroup": "0::/", "/sys/fs/cgroup/cpu.max": "1 0",
                      "/sys/fs/cgroup/memory.current": "-1", "/proc/meminfo": "MemAvailable: 3 MB"}):
            info = linux_fixture(data)
            self.assertIsNone(info["cpu_model"])
            self.assertIsNone(info["ram_available_bytes"])
            self.assertEqual(info["limits"], {})
            self.assertEqual(info["accelerators"], [])
            self.assertTrue(info["notes"])

    def test_namespace_root(self):
        info = linux_fixture({
            "/proc/self/cgroup": "0::/\r\n", "/proc/meminfo": "MemTotal: 16 kB\r\nMemFree: 8 kB\r\n",
            "/sys/fs/cgroup/memory.max": "4096", "/sys/fs/cgroup/memory.current": "1234"})
        self.assertEqual(info["limits"], {"memory_max_bytes": 4096, "memory_current_bytes": 1234})
        self.assertEqual(info["ram_total_bytes"], 16384)
        self.assertIsNone(info["ram_available_bytes"])


if __name__ == "__main__":
    unittest.main()
