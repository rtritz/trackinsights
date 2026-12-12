# Athlete card QR dependency

`qrcode.js` is the browser build of qrcode-generator 2.0.4 by Kazuhiko Arase,
vendored from the npm package. Its MIT license notice is preserved in the file.

Source: https://github.com/kazuhikoarase/qrcode-generator

This script is loaded only by the athlete dashboard. QR codes are generated
locally; no athlete information is sent to a third-party QR service.

## smartcrop.js

`smartcrop.js` is smartcrop 2.0.5 by Jonas Wagner (MIT license, header kept in
the file), copied unchanged from the npm package. The athlete card photo tool
uses it to find the person in an uploaded photo so the crop keeps them in frame.
It runs entirely in the browser and makes no network requests.
