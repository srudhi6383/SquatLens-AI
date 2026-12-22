### Technical Challenge: Windows Compatibility

Python MediaPipe failed during native library loading with Windows Error 4551.

The development machine had Smart App Control enabled.

Proposed solution:
Move pose inference to the officially supported
MediaPipe WebAssembly runtime in the browser, while retaining FastAPI for backend processing.

Validation:
Pending browser-based pose detection test.

Validation:

Browser-based MediaPipe initialization and single-frame pose detection succeeded with 33 estimated landmarks.

Windows Smart App Control remained enabled.

Visual inspection revealed partial shoulder/head occlusion caused by the barbell plate.

Landmark visibility scores alone are insufficient to establish anatomical accuracy.

