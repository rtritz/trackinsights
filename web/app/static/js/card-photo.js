/* Athlete card photos.
 *
 * Builds the photo version of a Blackout card in the browser, so the photo is
 * never uploaded. Three steps, each tuned for a card that has type down its
 * left side and open space on its right:
 *
 *   1. Crop to the card's 4:5 shape, putting the person on the open right side.
 *      Faces come from the browser's FaceDetector where it exists; otherwise
 *      smartcrop.js finds the most important region (skin, detail, colour).
 *   2. Even out the exposure: stretch the levels and pull the mid-tones toward
 *      a normal brightness, gently, so dark gym shots and bright outdoor shots
 *      both read.
 *   3. Darken only behind the type, shaped from the card's own letters, just
 *      enough that the brightest spot behind white text has a relative luminance
 *      of 0.18 or less. That is WCAG's 4.5:1 contrast for white text, so the
 *      words stay readable while the athlete stays bright.
 *
 * The server sends the card as a transparent layer (text, rail, logos and
 * their shadows), which is drawn last, on top of the prepared photo.
 */

// @ts-nocheck
(function () {
    const CARD_WIDTH = 1080;
    const CARD_HEIGHT = 1350;
    const CARD_ASPECT = CARD_WIDTH / CARD_HEIGHT;
    // Where the middle of the subject lands, as a share of the card.
    const SUBJECT_X = 0.68;
    const SUBJECT_Y = 0.45;
    const FACE_Y = 0.3;
    // A face this tall, as a share of the card height, reads as a portrait.
    const FACE_SHARE = 0.2;
    const MAX_AUTO_ZOOM = 2.2;
    const MAX_ZOOM = 3;
    // Above this the type stops meeting 4.5:1 against white.
    const TEXT_LUMINANCE = 0.16;
    const TEXT_PERCENTILE = 0.97;
    // Below this many photo pixels per card pixel, the card looks soft.
    const SHARP_ENOUGH = 0.6;
    const BLURRY = 0.4;
    const MASK_STEP = 4;

    const LINEAR = new Float32Array(256);
    for (let value = 0; value < 256; value += 1) {
        const channel = value / 255;
        LINEAR[value] = channel <= 0.04045 ? channel / 12.92 : ((channel + 0.055) / 1.055) ** 2.4;
    }
    const luminance = (red, green, blue) => 0.2126 * LINEAR[red] + 0.7152 * LINEAR[green] + 0.0722 * LINEAR[blue];
    const clamp = (value, low, high) => Math.min(high, Math.max(low, value));

    function makeCanvas(width, height) {
        const canvas = document.createElement('canvas');
        canvas.width = width;
        canvas.height = height;
        return canvas;
    }

    async function detectFaces(image) {
        if (typeof window.FaceDetector !== 'function') return [];
        try {
            const detector = new window.FaceDetector({fastMode: true, maxDetectedFaces: 5});
            const faces = await detector.detect(image);
            return faces.map(face => face.boundingBox).filter(box => box.width > 0 && box.height > 0);
        } catch (error) {
            return [];
        }
    }

    async function findSubject(image) {
        const width = image.naturalWidth;
        const height = image.naturalHeight;
        const faces = await detectFaces(image);
        if (faces.length) {
            const left = Math.min(...faces.map(face => face.x));
            const top = Math.min(...faces.map(face => face.y));
            const right = Math.max(...faces.map(face => face.x + face.width));
            const bottom = Math.max(...faces.map(face => face.y + face.height));
            const tallest = Math.max(...faces.map(face => face.height));
            return {x: (left + right) / 2, y: (top + bottom) / 2, faceHeight: tallest, source: 'face'};
        }
        if (window.smartcrop) {
            try {
                // The open side of the card is tall and narrow, so look for a
                // tall, narrow region; its middle is the subject.
                const result = await window.smartcrop.crop(image, {width: 60, height: 100, minScale: 0.6, ruleOfThirds: false});
                const crop = result.topCrop;
                if (crop) return {x: crop.x + crop.width / 2, y: crop.y + crop.height / 2, faceHeight: 0, source: 'smartcrop'};
            } catch (error) {
                console.warn('smartcrop failed', error);
            }
        }
        return {x: width / 2, y: height / 2, faceHeight: 0, source: 'center'};
    }

    /** Decide the crop, zoom and placement for one photo. */
    async function analyze(image) {
        const width = image.naturalWidth;
        const height = image.naturalHeight;
        const subject = await findSubject(image);
        const fullWidth = Math.min(width, height * CARD_ASPECT);
        let zoom = 1;
        if (subject.faceHeight > 0) {
            const wantedHeight = subject.faceHeight / FACE_SHARE;
            zoom = clamp((fullWidth / CARD_ASPECT) / wantedHeight, 1, MAX_AUTO_ZOOM);
        }
        return {
            width,
            height,
            fullWidth,
            subject,
            zoom,
            targetY: subject.faceHeight > 0 ? FACE_Y : SUBJECT_Y,
        };
    }

    function newAdjust() {
        return {zoom: 1, dx: 0, dy: 0};
    }

    /** The source rectangle for a plan plus the user's nudges, kept inside the photo. */
    function cropRect(plan, adjust) {
        const zoom = clamp(plan.zoom * adjust.zoom, 1, MAX_ZOOM);
        const cropWidth = plan.fullWidth / zoom;
        const cropHeight = cropWidth / CARD_ASPECT;
        const anchorX = plan.subject.x - SUBJECT_X * cropWidth;
        const anchorY = plan.subject.y - plan.targetY * cropHeight;
        const x = clamp(anchorX - adjust.dx * cropWidth, 0, plan.width - cropWidth);
        const y = clamp(anchorY - adjust.dy * cropHeight, 0, plan.height - cropHeight);
        return {x, y, width: cropWidth, height: cropHeight, zoom};
    }

    /** Move the photo by a share of the card; returns the nudges that fit. */
    function nudge(plan, adjust, shareX, shareY) {
        const moved = {...adjust, dx: adjust.dx + shareX, dy: adjust.dy + shareY};
        const rect = cropRect(plan, moved);
        const anchorX = plan.subject.x - SUBJECT_X * rect.width;
        const anchorY = plan.subject.y - plan.targetY * rect.height;
        return {...moved, dx: (anchorX - rect.x) / rect.width, dy: (anchorY - rect.y) / rect.height};
    }

    function sharpness(plan, adjust) {
        const perPixel = cropRect(plan, adjust).width / CARD_WIDTH;
        if (perPixel < BLURRY) return 'blurry';
        if (perPixel < SHARP_ENOUGH) return 'soft';
        return 'sharp';
    }

    // Where the card's type sits, softened into a halo. Cached per layer image.
    const masks = new WeakMap();
    function textMask(layer) {
        const cached = masks.get(layer);
        if (cached) return cached;
        const width = Math.ceil(CARD_WIDTH / MASK_STEP);
        const height = Math.ceil(CARD_HEIGHT / MASK_STEP);
        const canvas = makeCanvas(width, height);
        const context = canvas.getContext('2d');
        context.drawImage(layer, 0, 0, width, height);
        const pixels = context.getImageData(0, 0, width, height).data;
        let mask = new Float32Array(width * height);
        for (let index = 0; index < mask.length; index += 1) {
            mask[index] = pixels[index * 4 + 3] / 255;
        }
        // Grow the letters into one soft shadow behind the whole block of type:
        // a wide max filter joins the letters, then three wide box blurs (close
        // to a Gaussian) remove every edge, so no letter shapes show in the photo.
        mask = maxFilter(mask, width, height, 12);
        for (let pass = 0; pass < 3; pass += 1) mask = boxFilter(mask, width, height, 16);
        let peak = 0;
        for (let index = 0; index < mask.length; index += 1) peak = Math.max(peak, mask[index]);
        for (let y = 0; y < height; y += 1) {
            for (let x = 0; x < width; x += 1) {
                // The type is left-aligned, so the left side always gets a little shade.
                const left = clamp(1 - x / (width * 0.8), 0, 1) * 0.55;
                const index = y * width + x;
                mask[index] = clamp(Math.max(mask[index] / (peak || 1) * 1.25, left), 0, 1);
            }
        }
        const result = {mask, width, height};
        masks.set(layer, result);
        return result;
    }

    function maxFilter(source, width, height, radius) {
        const across = new Float32Array(source.length);
        for (let y = 0; y < height; y += 1) {
            for (let x = 0; x < width; x += 1) {
                let best = 0;
                for (let k = Math.max(0, x - radius); k <= Math.min(width - 1, x + radius); k += 1) {
                    best = Math.max(best, source[y * width + k]);
                }
                across[y * width + x] = best;
            }
        }
        const out = new Float32Array(source.length);
        for (let y = 0; y < height; y += 1) {
            for (let x = 0; x < width; x += 1) {
                let best = 0;
                for (let k = Math.max(0, y - radius); k <= Math.min(height - 1, y + radius); k += 1) {
                    best = Math.max(best, across[k * width + x]);
                }
                out[y * width + x] = best;
            }
        }
        return out;
    }

    function boxFilter(source, width, height, radius) {
        const across = new Float32Array(source.length);
        for (let y = 0; y < height; y += 1) {
            let sum = 0;
            let count = 0;
            for (let x = -radius; x < width; x += 1) {
                const add = x + radius;
                if (add < width) { sum += source[y * width + add]; count += 1; }
                const drop = x - radius - 1;
                if (drop >= 0) { sum -= source[y * width + drop]; count -= 1; }
                if (x >= 0) across[y * width + x] = sum / count;
            }
        }
        const out = new Float32Array(source.length);
        for (let x = 0; x < width; x += 1) {
            let sum = 0;
            let count = 0;
            for (let y = -radius; y < height; y += 1) {
                const add = y + radius;
                if (add < height) { sum += across[add * width + x]; count += 1; }
                const drop = y - radius - 1;
                if (drop >= 0) { sum -= across[drop * width + x]; count -= 1; }
                if (y >= 0) out[y * width + x] = sum / count;
            }
        }
        return out;
    }

    function sampleMask(textHalo, x, y) {
        const gx = clamp(x / MASK_STEP - 0.5, 0, textHalo.width - 1);
        const gy = clamp(y / MASK_STEP - 0.5, 0, textHalo.height - 1);
        const x0 = Math.floor(gx);
        const y0 = Math.floor(gy);
        const x1 = Math.min(x0 + 1, textHalo.width - 1);
        const y1 = Math.min(y0 + 1, textHalo.height - 1);
        const fx = gx - x0;
        const fy = gy - y0;
        const m = textHalo.mask;
        const top = m[y0 * textHalo.width + x0] * (1 - fx) + m[y0 * textHalo.width + x1] * fx;
        const bottom = m[y1 * textHalo.width + x0] * (1 - fx) + m[y1 * textHalo.width + x1] * fx;
        return top * (1 - fy) + bottom * fy;
    }

    /** Levels and mid-tone curve built from the cropped photo's own histogram. */
    function exposureCurve(pixels) {
        const counts = new Uint32Array(256);
        let total = 0;
        for (let index = 0; index < pixels.length; index += 16) {
            const value = Math.round(0.2126 * pixels[index] + 0.7152 * pixels[index + 1] + 0.0722 * pixels[index + 2]);
            counts[value] += 1;
            total += 1;
        }
        const percentile = share => {
            let seen = 0;
            for (let value = 0; value < 256; value += 1) {
                seen += counts[value];
                if (seen >= total * share) return value;
            }
            return 255;
        };
        const low = percentile(0.01);
        const high = Math.max(percentile(0.99), low + 1);
        const middle = percentile(0.5);
        // Stretch only part of the way, so a moody photo keeps its mood.
        const stretch = value => {
            const full = clamp((value - low) / (high - low), 0, 1);
            return value / 255 + 0.6 * (full - value / 255);
        };
        const stretchedMiddle = clamp(stretch(middle), 0.02, 0.98);
        const gamma = clamp(Math.log(0.42) / Math.log(stretchedMiddle), 0.7, 1.35);
        const curve = new Uint8ClampedArray(256);
        for (let value = 0; value < 256; value += 1) {
            curve[value] = Math.round(255 * clamp(stretch(value), 0, 1) ** gamma);
        }
        return curve;
    }

    /** How hard to darken behind the type so its brightest spots meet the target. */
    function scrimStrength(pixels, width, height, textHalo, scale) {
        const samples = [];
        const step = Math.max(1, Math.round(6 * scale));
        for (let y = 0; y < height; y += step) {
            for (let x = 0; x < width; x += step) {
                const halo = sampleMask(textHalo, x / scale, y / scale);
                if (halo < 0.75) continue;
                const index = (y * width + x) * 4;
                samples.push([luminance(pixels[index], pixels[index + 1], pixels[index + 2]), halo]);
            }
        }
        if (!samples.length) return 0;
        const brightAfter = strength => {
            const values = samples.map(([value, halo]) => value * (1 - strength * halo) ** 2.2);
            values.sort((a, b) => a - b);
            return values[Math.floor((values.length - 1) * TEXT_PERCENTILE)];
        };
        if (brightAfter(0) <= TEXT_LUMINANCE) return 0.25;
        let low = 0;
        let high = 0.95;
        for (let round = 0; round < 14; round += 1) {
            const middle = (low + high) / 2;
            if (brightAfter(middle) > TEXT_LUMINANCE) low = middle;
            else high = middle;
        }
        return Math.max(high, 0.25);
    }

    /**
     * Draw the photo card. scale 1 is the full 1080 x 1350 card; a smaller
     * scale is for the live preview while dragging.
     */
    function render(image, layer, plan, adjust, scale = 1) {
        const width = Math.round(CARD_WIDTH * scale);
        const height = Math.round(CARD_HEIGHT * scale);
        const canvas = makeCanvas(width, height);
        const context = canvas.getContext('2d');
        const rect = cropRect(plan, adjust);
        context.imageSmoothingQuality = 'high';
        context.drawImage(image, rect.x, rect.y, rect.width, rect.height, 0, 0, width, height);

        const frame = context.getImageData(0, 0, width, height);
        const pixels = frame.data;
        const curve = exposureCurve(pixels);
        for (let index = 0; index < pixels.length; index += 4) {
            // A touch less colour keeps busy backgrounds from fighting the type.
            const red = curve[pixels[index]];
            const green = curve[pixels[index + 1]];
            const blue = curve[pixels[index + 2]];
            const grey = 0.2126 * red + 0.7152 * green + 0.0722 * blue;
            pixels[index] = red + (grey - red) * 0.12;
            pixels[index + 1] = green + (grey - green) * 0.12;
            pixels[index + 2] = blue + (grey - blue) * 0.12;
        }

        const textHalo = textMask(layer);
        const strength = scrimStrength(pixels, width, height, textHalo, scale);
        for (let y = 0; y < height; y += 1) {
            const down = y / height;
            // A light frame at the top and bottom edges ties the photo to the card.
            const edge = Math.max(0, 0.22 * (1 - down / 0.16), 0.3 * ((down - 0.72) / 0.28));
            for (let x = 0; x < width; x += 1) {
                const halo = sampleMask(textHalo, x / scale, y / scale);
                const keep = clamp((1 - strength * halo) * (1 - edge), 0.04, 1);
                const index = (y * width + x) * 4;
                pixels[index] *= keep;
                pixels[index + 1] *= keep;
                pixels[index + 2] *= keep;
            }
        }
        context.putImageData(frame, 0, 0);
        context.drawImage(layer, 0, 0, width, height);
        return {canvas, sharpness: sharpness(plan, adjust), scrim: strength};
    }

    window.CardPhoto = {analyze, newAdjust, cropRect, nudge, render, sharpness, MAX_ZOOM};
})();
