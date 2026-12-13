import tempfile
import unittest
from pathlib import Path

from bhash_studio.android import Toolchain
from bhash_studio.settings import load_settings, save_settings


class CompilerSettingsTests(unittest.TestCase):
    def test_windows_upgrade_uses_bundle_until_custom_compiler_is_selected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            settings = root / "settings.json"
            legacy = root / "bhash-compiler-0.25.0.jar"
            legacy.touch()
            bundle = Toolchain(compiler=str(root / "bhash-compiler-0.33.0.jar"))
            old = Toolchain(compiler=str(legacy), sdk=str(root))
            save_settings(settings, old, "emulator-5554")
            selected, device = load_settings(settings, bundle, installed=True)
            self.assertEqual(selected.compiler, bundle.compiler)
            self.assertEqual(selected.sdk, old.sdk)
            self.assertEqual(device, "emulator-5554")
            self.assertEqual(load_settings(settings, bundle)[0].compiler, old.compiler)

            save_settings(settings, old, device, compiler_override=True)
            self.assertEqual(load_settings(settings, bundle, installed=True)[0].compiler, old.compiler)
            legacy.unlink()
            self.assertEqual(load_settings(settings, bundle, installed=True)[0].compiler, bundle.compiler)

            save_settings(settings, bundle, device, compiler_override=False)
            next_bundle = Toolchain(compiler=str(root / "bhash-compiler-next.jar"))
            self.assertEqual(load_settings(settings, next_bundle, installed=True), (next_bundle, device))
