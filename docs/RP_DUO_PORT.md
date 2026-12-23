# RP Duo on the updated Android branch

This branch starts at upstream Android commit `4e0821dfd674`. The complete alpha13 runtime, including the HUD, vibration, Vulkan, storage and prewarm changes, is preserved at [598aed9](https://github.com/radium-wang/nx2androidX/tree/598aed9fd4619eb25997411d556c9bde2fa9267e). Use that commit to reproduce the older setup.

Two independent tools carry forward here.

* `nxnative/dm/android/tools/prewarm_pairs.py` reads a DMSV bundle and a list of vertex and fragment keys to produce the PWA1 input used by the older experimental runtime. This branch can generate the manifest offline. It does not enable a runtime reader.
* `shadow512_cuts()` returns two optional changes scoped to the 1.9.0 build. The default game profile stays untouched. The test checks the identifiers, lengths and separation from the default cuts. It does not check image quality or frame rate.

Run the host checks from the repository root.

```sh
python3 -B -m unittest discover -s tests -p test_rp_duo_tools.py
python3 -B -m unittest discover -s tests -p test_dmsv.py
```

The newer player removed two HUD source files and split the Vulkan executor. The old runtime changes require a separate port and device verification. This is a development branch with no APK release.
