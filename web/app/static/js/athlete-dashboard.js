/* Athlete dashboard.
 *
 * Moved out of athlete-dashboard.html, where it sat as 413 lines inside a
 * <script> tag. Living here it gets syntax checking, it can be cached by the
 * browser, and "where is the code for this page?" has the obvious answer: the
 * file named after the page.
 *
 * It takes the athlete from a data- attribute on the page rather than from a
 * Jinja expression, which is what made moving it safe -- keep it that way.
 */

// @ts-nocheck
document.addEventListener('DOMContentLoaded', async function () {
const loadingState = document.getElementById('loading-state');
const errorState = document.getElementById('error-state');
const dashboardContent = document.getElementById('dashboard-content');
const athleteId = Number(dashboardContent?.dataset?.athleteId);
const shareButton = document.getElementById('copy-dashboard-link');
const shareStatus = document.getElementById('share-dashboard-status');

    if (!Number.isFinite(athleteId) || athleteId <= 0) {
        console.error('Invalid athlete identifier for dashboard view.');
        loadingState.classList.add('hidden');
        errorState.classList.remove('hidden');
        return;
    }

    const copyTextToClipboard = async (text) => {
        const fallbackCopy = () => {
            const textarea = document.createElement('textarea');
            textarea.value = text;
            textarea.setAttribute('readonly', 'true');
            textarea.style.position = 'absolute';
            textarea.style.left = '-9999px';
            document.body.appendChild(textarea);
            textarea.select();
            try {
                const successful = document.execCommand('copy');
                document.body.removeChild(textarea);
                return successful;
            } catch (error) {
                document.body.removeChild(textarea);
                return false;
            }
        };

        if (navigator?.clipboard?.writeText && window.isSecureContext) {
            try {
                await navigator.clipboard.writeText(text);
                return true;
            } catch (error) {
                console.warn('Clipboard copy failed, falling back', error);
                return fallbackCopy();
            }
        }

        return fallbackCopy();
    };

    const setShareStatus = (message, tone = 'muted') => {
        if (!shareStatus) {
            return;
        }
        shareStatus.textContent = message;
        shareStatus.classList.remove('text-success', 'text-error', 'text-muted');
        const toneClass = tone === 'success' ? 'text-success' : tone === 'error' ? 'text-error' : 'text-muted';
        shareStatus.classList.add('text-xs', toneClass);
    };

    const resetShareButton = () => {
        if (!shareButton) {
            return;
        }
        shareButton.disabled = false;
        shareButton.textContent = 'Copy share link';
    };

    const handleShareButtonClick = async () => {
        if (!shareButton) {
            return;
        }
        const url = window.location.href.split('#')[0];
        shareButton.disabled = true;
        const succeeded = await copyTextToClipboard(url);
        if (succeeded) {
            shareButton.textContent = 'Link copied!';
            setShareStatus('Copied to clipboard', 'success');
        } else {
            shareButton.textContent = 'Copy failed';
            setShareStatus('Unable to copy link', 'error');
        }
        setTimeout(resetShareButton, 1800);
    };

    if (shareButton) {
        shareButton.addEventListener('click', handleShareButtonClick);
    }

    function initializeAthleteCard(athlete, allCards, problem) {
        // Links point at the public site so they work away from this computer;
        // a tunnel or the deployed site shares its own address.
        const isLocalHost = /^(localhost|127\.0\.0\.1|\[::1\])$/.test(window.location.hostname);
        const siteOrigin = isLocalHost ? 'https://www.trackinsights.org' : window.location.origin;
        const dashboardUrl = `${siteOrigin}/athlete-dashboard/${athleteId}`;
        const name = athlete.full_name || 'Athlete';
        const status = document.getElementById('athlete-card-share-status');
        const setStatus = message => { status.textContent = message; };
        const section = document.getElementById('athlete-cards');
        const detail = document.getElementById('athlete-card-detail');
        const stack = document.getElementById('athlete-card-stack');
        const position = document.getElementById('athlete-card-position');
        const previousButton = document.getElementById('athlete-card-previous');
        const nextButton = document.getElementById('athlete-card-next');
        const archiveButton = document.getElementById('athlete-card-archive');
        const photoButton = document.getElementById('athlete-card-photo');
        const photoInput = document.getElementById('athlete-card-photo-input');
        const photoNote = document.getElementById('athlete-card-photo-note');
        const photoTools = document.getElementById('athlete-card-photo-tools');
        const adjustButton = document.getElementById('athlete-card-photo-adjust');
        const resetButton = document.getElementById('athlete-card-photo-reset');
        const zoomWrap = document.getElementById('athlete-card-zoom-wrap');
        const zoomInput = document.getElementById('athlete-card-zoom');
        const styleGroup = document.getElementById('athlete-card-photo-styles');
        const styleButtons = [...styleGroup.querySelectorAll('[data-style]')];
        const designButtons = [...document.querySelectorAll('.athlete-card-design')];
        const imageButtons = ['athlete-card-instagram', 'athlete-card-snapchat', 'athlete-card-download']
            .map(id => document.getElementById(id));
        const isMobile = Boolean(navigator.userAgentData?.mobile || /Android|iPhone|iPad|iPod/i.test(navigator.userAgent)
            || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1));
        const downloadButton = document.getElementById('athlete-card-download');
        if (isMobile) {
            downloadButton.classList.add('athlete-card-mobile');
            downloadButton.querySelector('span').textContent = 'Add to Photos';
        }
        // The server paints each card once per design; the browser keeps the PNGs.
        const cardImages = new Map();
        const designs = designButtons.map(button => button.dataset.design);
        const PHOTO_DESIGN = 'E';
        let design = 'E';
        let selectedCard = 0;
        let sharingImage = false;
        let photo = null;
        let photoVersion = 0;
        let adjusting = false;
        let photoSharpness = 'sharp';

        // Only the athlete's latest season and the PR cards show at first; the
        // rest wait behind the "Past seasons" button.
        const seasonYears = allCards.filter(card => card.kind !== 'pr').map(card => card.year);
        const latestYear = seasonYears.length ? Math.max(...seasonYears) : null;
        const currentCards = allCards.filter(card => card.kind === 'pr' || card.year === latestYear);
        const archivedCount = allCards.length - currentCards.length;
        let showArchive = false;
        let cards = currentCards;

        const titleCase = value => String(value || '').toLowerCase()
            .replace(/(^|[\s'\-(])([a-z])/g, (match, lead, letter) => lead + letter.toUpperCase());
        const displayFirst = titleCase(athlete.first) || titleCase(name);
        document.getElementById('athlete-card-caption').textContent =
            `Share ${displayFirst}'s athlete cards.`;

        function cardLink(card) {
            if (!card) return `${dashboardUrl}#athlete-cards`;
            return `${dashboardUrl}?card=${encodeURIComponent(card.card_id)}&design=${design}#athlete-cards`;
        }

        document.getElementById('athlete-card-copy').addEventListener('click', async () => {
            const link = cardLink(cards[selectedCard]);
            const copied = await copyTextToClipboard(link);
            setStatus(copied ? 'Link copied. It opens this card on the athlete page.' : `Copy this link: ${link}`);
        });

        function updateImageButtons() {
            const image = cards.length ? cardImages.get(imageKey(selectedCard)) : null;
            imageButtons.forEach(button => {
                const needsImage = button.id === 'athlete-card-download';
                button.disabled = !cards.length || sharingImage || (needsImage && !image?.blob);
            });
        }

        if (problem || !allCards.length) {
            const emptyMessage = problem
                ? 'Athlete cards cannot be drawn on this server yet: ' + problem
                : 'No postseason cards yet. Place at a sectional, regional, or state meet to earn one.';
            const empty = document.createElement('div');
            empty.className = 'athlete-card-empty';
            empty.textContent = emptyMessage;
            stack.replaceChildren(empty);
            position.textContent = '0 / 0';
            previousButton.disabled = true;
            nextButton.disabled = true;
            designButtons.forEach(button => { button.disabled = true; });
            photoButton.disabled = true;
            detail.textContent = '';
            cards = [];
            updateImageButtons();
            return;
        }

        function cardLabel(card) {
            const second = card.acc2 ? `, ${card.acc2}` : '';
            return `${card.year} ${card.meet_type} ${card.event}: ${card.acc1}${second}`;
        }

        function cardDetail(card) {
            const second = card.acc2 ? ` · ${card.acc2}` : '';
            const meet = card.kind === 'pr'
                ? `${card.event} · ${card.result}`
                : `${card.year} ${card.meet_type} · ${card.event} · ${card.result}`;
            return `<strong>${TI.esc(card.acc1)}${TI.esc(second)}</strong>${TI.esc(meet)}`;
        }

        const usesPhoto = () => Boolean(photo) && design === PHOTO_DESIGN;

        function imageKey(index) {
            const photoTag = usesPhoto() ? `photo${photoVersion}` : 'plain';
            return `${cards[index].card_id}-${design}-${photoTag}`;
        }

        // The card HTML is 1080px wide; scale it down to whatever width the deck has.
        function scaleFaces() {
            const width = stack.getBoundingClientRect().width;
            if (width > 0) stack.style.setProperty('--athlete-card-scale', (width - 6) / 1080);
        }
        if (typeof ResizeObserver === 'function') {
            new ResizeObserver(scaleFaces).observe(stack);
        } else {
            window.addEventListener('resize', scaleFaces);
        }

        let suppressClickUntil = 0;
        let cardButtons = [];

        function buildDeck(selectId) {
            stack.replaceChildren();
            cardButtons = cards.map((card, index) => {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'athlete-card-option';
                button.setAttribute('aria-label', cardLabel(card));
                const face = document.createElement('span');
                face.className = 'athlete-card-face';
                face.setAttribute('aria-hidden', 'true');
                // The face's iframe is made later, by syncFrames(), only while
                // this card is on top or next to it.
                button.appendChild(face);
                button.addEventListener('click', () => {
                    if (adjusting || Date.now() < suppressClickUntil) return;
                    // Only the top card can be clicked to step forward.
                    if (index !== selectedCard || cards.length < 2) return;
                    selectCard((selectedCard + 1) % cards.length);
                });
                button.addEventListener('keydown', event => {
                    let next;
                    if (event.key === 'ArrowRight') next = (selectedCard + 1) % cards.length;
                    if (event.key === 'ArrowLeft') next = (selectedCard - 1 + cards.length) % cards.length;
                    if (event.key === 'Home') next = 0;
                    if (event.key === 'End') next = cards.length - 1;
                    if (next === undefined) return;
                    event.preventDefault();
                    selectCard(next);
                    cardButtons[next].focus();
                });
                stack.appendChild(button);
                return button;
            });
            scaleFaces();
            const single = cards.length < 2;
            previousButton.disabled = single;
            nextButton.disabled = single;
            const found = cards.findIndex(card => card.card_id === selectId);
            selectCard(found >= 0 ? found : 0);
        }

        function updateArchiveButton() {
            archiveButton.hidden = archivedCount === 0;
            archiveButton.setAttribute('aria-pressed', String(showArchive));
            archiveButton.textContent = showArchive ? 'Hide past seasons' : `Past seasons (${archivedCount})`;
            archiveButton.setAttribute('aria-label', showArchive
                ? 'Hide cards from older seasons'
                : `Show ${archivedCount} card${archivedCount === 1 ? '' : 's'} from older seasons`);
        }

        function setArchive(show, selectId) {
            showArchive = show;
            cards = show ? allCards : currentCards;
            updateArchiveButton();
            buildDeck(selectId);
        }
        archiveButton.addEventListener('click', () => {
            const keep = cards[selectedCard]?.card_id;
            setArchive(!showArchive, keep);
            setStatus(showArchive ? 'Showing every season.' : 'Showing the latest season and playoff PRs.');
        });

        // The card as a transparent layer of type and logos, drawn over the photo.
        const photoLayers = new Map();
        function loadPhotoLayer(card) {
            if (!photoLayers.has(card.card_id)) {
                const pending = fetch(card.photo_url).then(response => {
                    if (!response.ok) throw new Error(`Card layer request failed (${response.status}).`);
                    return response.blob();
                }).then(async blob => {
                    const objectUrl = URL.createObjectURL(blob);
                    try {
                        return await loadImage(objectUrl);
                    } finally {
                        URL.revokeObjectURL(objectUrl);
                    }
                });
                pending.catch(() => photoLayers.delete(card.card_id));
                photoLayers.set(card.card_id, pending);
            }
            return photoLayers.get(card.card_id);
        }

        let previewFrame = 0;
        function showPhotoPreview() {
            cancelAnimationFrame(previewFrame);
            previewFrame = requestAnimationFrame(drawPhotoPreview);
        }

        async function drawPhotoPreview() {
            const card = cards[selectedCard];
            cardButtons.forEach((button, index) => {
                if (index === selectedCard && usesPhoto()) return;
                button.querySelector('.athlete-card-photo-preview')?.remove();
            });
            if (!card || !usesPhoto()) return;
            let layer;
            try {
                layer = await loadPhotoLayer(card);
            } catch (error) {
                console.warn('Photo layer unavailable', error);
                setStatus('The photo card could not be drawn right now. Try again in a moment.');
                return;
            }
            if (!usesPhoto() || cards[selectedCard] !== card) return;
            const face = cardButtons[selectedCard].querySelector('.athlete-card-face');
            let preview = face.querySelector('.athlete-card-photo-preview');
            if (!preview) {
                preview = document.createElement('canvas');
                preview.className = 'athlete-card-photo-preview';
                preview.width = 540;
                preview.height = 675;
                face.appendChild(preview);
            }
            const result = window.CardPhoto.render(photo.image, layer, photo.plan, photo.adjust, 0.5, photo.style);
            preview.getContext('2d').drawImage(result.canvas, 0, 0, preview.width, preview.height);
            photoSharpness = result.sharpness;
            updatePhotoButton();
        }

        // Each card face is a live iframe of the card's HTML, which is heavy, so
        // only the top card and its two neighbours (the ones a step can bring
        // up next) get one; the rest are made as the deck moves. A frame
        // already made stays, unless the design changes while it is out of
        // reach (dropFar), so stepping back and forth never reloads it.
        function nearTop(index) {
            if (cards.length < 2) return index === selectedCard;
            const depth = (index - selectedCard + cards.length) % cards.length;
            return depth <= 1 || depth === cards.length - 1;
        }
        function syncFrames(dropFar = false) {
            cardButtons.forEach((button, index) => {
                const face = button.querySelector('.athlete-card-face');
                let frame = face.querySelector('iframe');
                if (!nearTop(index)) {
                    if (frame && dropFar) frame.remove();
                    return;
                }
                const src = cards[index].html_url[design];
                if (!frame) {
                    frame = document.createElement('iframe');
                    frame.title = cardLabel(cards[index]);
                    frame.loading = 'lazy';
                    frame.tabIndex = -1;
                    frame.setAttribute('scrolling', 'no');
                    // Under the photo preview canvas, if there is one.
                    face.prepend(frame);
                }
                if (frame.dataset.design !== design) {
                    frame.dataset.design = design;
                    frame.src = src;
                }
            });
        }

        function selectCard(index) {
            selectedCard = index;
            syncFrames();
            cardButtons.forEach((button, cardIndex) => {
                const depth = (cardIndex - index + cards.length) % cards.length;
                // Only the top few cards fan out; the rest wait behind them so a
                // long season does not push the deck across the page.
                button.style.setProperty('--stack-index', Math.min(depth, 3));
                button.classList.toggle('athlete-card-option-deep', depth > 3);
                button.setAttribute('aria-pressed', String(cardIndex === index));
            });
            position.textContent = `${index + 1} / ${cards.length}`;
            detail.innerHTML = cardDetail(cards[index]);
            prepareCardImage(index).then(showPhotoPreview);
            showPhotoPreview();
            // Warm the neighbours so the next step is instant.
            if (cards.length > 1) {
                prepareCardImage((index + 1) % cards.length);
                prepareCardImage((index - 1 + cards.length) % cards.length);
            }
            updateImageButtons();
        }

        function setDesign(next) {
            if (next === design || !designs.includes(next)) return;
            design = next;
            if (design !== PHOTO_DESIGN) adjusting = false;
            designButtons.forEach(button => {
                button.setAttribute('aria-pressed', String(button.dataset.design === design));
            });
            // Reload only the frames near the top; the others go, and are
            // made in the new design when the deck reaches them.
            syncFrames(true);
            prepareCardImage(selectedCard).then(showPhotoPreview);
            showPhotoPreview();
            updatePhotoButton();
            updateImageButtons();
        }
        designButtons.forEach(button => {
            button.addEventListener('click', () => setDesign(button.dataset.design));
        });

        const stepCard = delta => {
            if (cards.length < 2) return;
            selectCard((selectedCard + delta + cards.length) % cards.length);
        };
        previousButton.addEventListener('click', () => stepCard(-1));
        nextButton.addEventListener('click', () => stepCard(1));

        // Swipe through the deck on touch screens and with a mouse drag.
        let dragStartX = null;
        let dragPointer = null;
        // In adjust mode one finger (or the mouse) moves the photo and two
        // fingers pinch to zoom it; outside adjust mode a drag swipes the deck.
        const photoPointers = new Map();
        let photoDrag = null;
        let photoPinch = null;
        const cardShare = (clientX, clientY) => {
            const box = stack.getBoundingClientRect();
            return {x: (clientX - box.left) / box.width, y: (clientY - box.top) / box.height, box};
        };
        function clearPhotoGesture() {
            photoPointers.forEach((point, pointerId) => {
                if (stack.hasPointerCapture(pointerId)) stack.releasePointerCapture(pointerId);
            });
            photoPointers.clear();
            photoDrag = null;
            photoPinch = null;
        }
        function startPhotoGesture() {
            const points = [...photoPointers.values()];
            photoDrag = null;
            photoPinch = null;
            if (points.length === 1) {
                photoDrag = {x: points[0].x, y: points[0].y, adjust: photo.adjust};
            } else if (points.length >= 2) {
                const [first, second] = points;
                photoPinch = {
                    distance: Math.hypot(second.x - first.x, second.y - first.y) || 1,
                    midX: (first.x + second.x) / 2,
                    midY: (first.y + second.y) / 2,
                    adjust: photo.adjust,
                };
            }
        }
        stack.addEventListener('pointerdown', event => {
            if (event.button !== undefined && event.button !== 0) return;
            if (adjusting && usesPhoto()) {
                photoPointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
                stack.setPointerCapture(event.pointerId);
                startPhotoGesture();
                event.preventDefault();
                return;
            }
            if (cards.length < 2) return;
            dragStartX = event.clientX;
            dragPointer = event.pointerId;
            stack.classList.add('athlete-card-stack-dragging');
        });
        stack.addEventListener('pointermove', event => {
            if (!adjusting || !photoPointers.has(event.pointerId)) return;
            photoPointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
            const points = [...photoPointers.values()];
            if (photoPinch && points.length >= 2) {
                const [first, second] = points;
                const distance = Math.hypot(second.x - first.x, second.y - first.y) || 1;
                const middle = cardShare((first.x + second.x) / 2, (first.y + second.y) / 2);
                const start = cardShare(photoPinch.midX, photoPinch.midY);
                const zoomed = window.CardPhoto.zoomAt(photo.plan, photoPinch.adjust,
                    photoPinch.adjust.zoom * distance / photoPinch.distance, start.x, start.y);
                photo.adjust = window.CardPhoto.nudge(photo.plan, zoomed, middle.x - start.x, middle.y - start.y);
            } else if (photoDrag) {
                const box = stack.getBoundingClientRect();
                photo.adjust = window.CardPhoto.nudge(photo.plan, photoDrag.adjust,
                    (event.clientX - photoDrag.x) / box.width, (event.clientY - photoDrag.y) / box.height);
            } else {
                return;
            }
            zoomInput.value = String(photo.adjust.zoom);
            showPhotoPreview();
        });
        const endPhotoDrag = event => {
            if (!adjusting) clearPhotoGesture();
            if (!photoPointers.has(event.pointerId)) return false;
            photoPointers.delete(event.pointerId);
            if (photoPointers.size) {
                // One finger lifted from a pinch: carry on moving with the other.
                startPhotoGesture();
                return true;
            }
            photoDrag = null;
            photoPinch = null;
            commitPhotoChange();
            return true;
        };
        const endDrag = event => {
            if (endPhotoDrag(event)) return;
            if (dragStartX === null || event.pointerId !== dragPointer) return;
            const distance = event.clientX - dragStartX;
            dragStartX = null;
            dragPointer = null;
            stack.classList.remove('athlete-card-stack-dragging');
            if (Math.abs(distance) < 40) return;
            event.preventDefault();
            stepCard(distance < 0 ? 1 : -1);
            // A swipe must not also count as a tap on the card underneath.
            suppressClickUntil = Date.now() + 350;
        };
        stack.addEventListener('pointerup', endDrag);
        stack.addEventListener('pointercancel', event => {
            endPhotoDrag(event);
            dragStartX = null;
            dragPointer = null;
            stack.classList.remove('athlete-card-stack-dragging');
        });

        // A horizontal wheel or trackpad swipe steps too, one card per gesture.
        let wheelBusyUntil = 0;
        // In adjust mode the wheel or a trackpad pinch zooms the photo.
        let wheelCommit = 0;
        stack.addEventListener('wheel', event => {
            if (!adjusting || !usesPhoto()) return;
            event.preventDefault();
            const point = cardShare(event.clientX, event.clientY);
            const factor = Math.exp(-event.deltaY * (event.ctrlKey ? 0.01 : 0.002));
            photo.adjust = window.CardPhoto.zoomAt(photo.plan, photo.adjust, photo.adjust.zoom * factor, point.x, point.y);
            zoomInput.value = String(photo.adjust.zoom);
            showPhotoPreview();
            clearTimeout(wheelCommit);
            wheelCommit = setTimeout(commitPhotoChange, 250);
        }, {passive: false});

        // Keyboard: arrows move the photo (Shift for bigger steps), + and - zoom.
        stack.addEventListener('keydown', event => {
            if (!adjusting || !usesPhoto()) return;
            const step = event.shiftKey ? 0.1 : 0.02;
            const moves = {ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step]};
            if (moves[event.key]) {
                photo.adjust = window.CardPhoto.nudge(photo.plan, photo.adjust, ...moves[event.key]);
            } else if (event.key === '+' || event.key === '=') {
                photo.adjust = window.CardPhoto.zoomAt(photo.plan, photo.adjust, photo.adjust.zoom * 1.1);
            } else if (event.key === '-' || event.key === '_') {
                photo.adjust = window.CardPhoto.zoomAt(photo.plan, photo.adjust, photo.adjust.zoom / 1.1);
            } else if (event.key === 'Escape' || event.key === 'Enter') {
                setAdjusting(false);
            } else {
                return;
            }
            event.preventDefault();
            zoomInput.value = String(photo.adjust.zoom);
            showPhotoPreview();
            clearTimeout(wheelCommit);
            wheelCommit = setTimeout(commitPhotoChange, 250);
        });

        stack.addEventListener('wheel', event => {
            if (adjusting || cards.length < 2) return;
            if (Math.abs(event.deltaX) <= Math.abs(event.deltaY) || Math.abs(event.deltaX) < 12) return;
            event.preventDefault();
            const now = Date.now();
            if (now < wheelBusyUntil) return;
            wheelBusyUntil = now + 450;
            stepCard(event.deltaX > 0 ? 1 : -1);
        }, {passive: false});

        const loadImage = src => new Promise((resolve, reject) => {
            const image = new Image();
            image.onload = () => resolve(image);
            image.onerror = () => reject(new Error('Image could not be read.'));
            image.src = src;
        });

        // The photo never leaves the browser: card-photo.js crops it, evens out
        // its exposure and darkens it behind the type, then the card's own
        // transparent layer goes on top. The server never receives the photo.
        async function renderPhotoCard(card) {
            const layer = await loadPhotoLayer(card);
            const result = window.CardPhoto.render(photo.image, layer, photo.plan, photo.adjust, 1, photo.style);
            return new Promise((resolve, reject) => {
                result.canvas.toBlob(blob => (blob ? resolve(blob) : reject(new Error('Photo card could not be made.'))), 'image/png');
            });
        }

        function prepareCardImage(index) {
            const key = imageKey(index);
            const thisDesign = design;
            const withPhoto = usesPhoto();
            let image = cardImages.get(key);
            if (image) return image.pending;
            image = {blob: null, file: null, pending: null};
            cardImages.set(key, image);
            const card = cards[index];
            const filename = withPhoto
                ? card.download_name[thisDesign].replace(/\.png$/, '-photo.png')
                : card.download_name[thisDesign];
            // Fetch before a tap: awaiting the download inside the click handler
            // can lose the transient activation required by iOS Safari's share sheet.
            const source = withPhoto
                ? renderPhotoCard(card)
                : fetch(card.png_url[thisDesign]).then(response => {
                    if (!response.ok) throw new Error(`Card image request failed (${response.status}).`);
                    return response.blob();
                });
            image.pending = source.then(blob => {
                image.blob = blob;
                image.file = typeof File === 'function' ? new File([blob], filename, {type: 'image/png'}) : null;
            }).catch(error => {
                console.warn('Card image unavailable:', error);
                cardImages.delete(key);
                if (cards[selectedCard] === card && design === thisDesign) {
                    setStatus('The card image is not available right now. Try again in a moment.');
                }
            }).finally(updateImageButtons);
            return image.pending;
        }

        function forgetPhotoImages() {
            cardImages.forEach((image, key) => {
                if (key.includes('-photo')) cardImages.delete(key);
            });
        }

        // A finished drag, zoom or reset makes the full-size card again.
        function commitPhotoChange() {
            photoVersion += 1;
            forgetPhotoImages();
            prepareCardImage(selectedCard);
            showPhotoPreview();
            updateImageButtons();
        }

        function updatePhotoButton() {
            photoButton.textContent = photo ? 'Remove photo' : 'Add your photo';
            photoButton.setAttribute('aria-pressed', String(Boolean(photo)));
            photoTools.hidden = !photo || design !== PHOTO_DESIGN;
            styleGroup.hidden = photoTools.hidden;
            styleButtons.forEach(button => {
                button.setAttribute('aria-pressed', String(Boolean(photo) && button.dataset.style === photo.style));
            });
            adjustButton.textContent = adjusting ? 'Done' : 'Move & zoom';
            adjustButton.setAttribute('aria-pressed', String(adjusting));
            zoomWrap.hidden = !adjusting;
            stack.classList.toggle('athlete-card-stack-adjusting', adjusting && usesPhoto());
            photoNote.hidden = !photo;
            if (!photo) return;
            if (design !== PHOTO_DESIGN) {
                photoNote.textContent = 'Photos show on the Blackout design. Switch back to Blackout to use it.';
                return;
            }
            const parts = [];
            if (adjusting) parts.push('Drag to move your photo. Pinch, scroll or use the slider to zoom.');
            if (photoSharpness === 'blurry') parts.push('This photo is small, so the card may look blurry. A bigger photo will look sharper.');
            else if (photo.plan.outOfFocus) parts.push('This photo looks out of focus. A sharper shot will look better on the card.');
            else if (photoSharpness === 'soft') parts.push('Zoomed in this far, the photo looks a little soft.');
            parts.push('Your photo stays on this device. It is never uploaded.');
            photoNote.textContent = parts.join(' ');
        }

        function setAdjusting(next) {
            adjusting = next && usesPhoto();
            if (adjusting) {
                stack.tabIndex = 0;
                stack.setAttribute('aria-label', 'Photo position. Arrow keys move it, plus and minus zoom, Enter when done.');
                stack.focus({preventScroll: true});
            } else {
                stack.removeAttribute('tabindex');
                stack.removeAttribute('aria-label');
                clearPhotoGesture();
            }
            zoomInput.value = String(photo ? photo.adjust.zoom : 1);
            updatePhotoButton();
        }

        adjustButton.addEventListener('click', () => {
            setAdjusting(!adjusting);
            setStatus(adjusting ? 'Drag to move your photo. Pinch, scroll or use the slider to zoom.' : 'Photo placed.');
        });

        zoomInput.addEventListener('input', () => {
            if (!photo) return;
            photo.adjust = window.CardPhoto.zoomAt(photo.plan, photo.adjust, Number(zoomInput.value));
            showPhotoPreview();
        });
        zoomInput.addEventListener('change', () => {
            if (photo) commitPhotoChange();
        });

        const styleNames = {color: 'Color', bw: 'Black and white', team: 'School color'};
        styleButtons.forEach(button => {
            button.addEventListener('click', () => {
                if (!photo || photo.style === button.dataset.style) return;
                photo.style = button.dataset.style;
                commitPhotoChange();
                updatePhotoButton();
                setStatus(`${styleNames[photo.style]} photo.`);
            });
        });

        resetButton.addEventListener('click', () => {
            if (!photo) return;
            photo.adjust = window.CardPhoto.newAdjust();
            zoomInput.value = '1';
            commitPhotoChange();
            setStatus('Photo back to the automatic placement.');
        });

        photoButton.addEventListener('click', () => {
            if (!photo) {
                photoInput.click();
                return;
            }
            photo = null;
            forgetPhotoImages();
            setAdjusting(false);
            prepareCardImage(selectedCard);
            showPhotoPreview();
            updateImageButtons();
            setStatus('Photo removed.');
        });


        photoInput.addEventListener('change', async () => {
            const file = photoInput.files && photoInput.files[0];
            photoInput.value = '';
            if (!file) return;
            if (!file.type.startsWith('image/')) {
                setStatus('Choose a photo file, like a JPG or PNG.');
                return;
            }
            if (!window.CardPhoto) {
                setStatus('The photo tool did not load. Refresh the page and try again.');
                return;
            }
            const objectUrl = URL.createObjectURL(file);
            setStatus('Finding you in the photo...');
            try {
                const image = await loadImage(objectUrl);
                const plan = await window.CardPhoto.analyze(image);
                forgetPhotoImages();
                photo = {image, plan, adjust: window.CardPhoto.newAdjust(), style: 'color'};
                photoVersion += 1;
                setDesign(PHOTO_DESIGN);
                await prepareCardImage(selectedCard);
                setAdjusting(true);
                showPhotoPreview();
                updateImageButtons();
                setStatus('Photo added. Drag to move it, pinch or scroll to zoom, then tap Done.');
            } catch (error) {
                console.warn('Photo could not be used', error);
                setStatus('That photo could not be opened. Try a JPG or PNG.');
            } finally {
                URL.revokeObjectURL(objectUrl);
            }
        });

        // A copied link opens this page at the card it was copied from.
        const linkParams = new URLSearchParams(window.location.search);
        const linkedId = linkParams.get('card');
        const linkedDesign = (linkParams.get('design') || '').toUpperCase();
        if (designs.includes(linkedDesign)) {
            design = linkedDesign;
        }
        designButtons.forEach(button => {
            button.setAttribute('aria-pressed', String(button.dataset.design === design));
        });
        updatePhotoButton();
        const linkedArchived = linkedId && !currentCards.some(card => card.card_id === linkedId)
            && allCards.some(card => card.card_id === linkedId);
        setArchive(Boolean(linkedArchived), linkedId);
        if (linkedId || window.location.hash === '#athlete-cards') {
            // The sections above fill in as their data arrives, so wait a beat
            // before scrolling or the card lands off screen.
            setTimeout(() => {
                const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
                section.scrollIntoView({behavior: calm ? 'auto' : 'smooth', block: 'center'});
            }, 200);
        }

        function downloadCardImage(image, filename) {
            const objectUrl = URL.createObjectURL(image.blob);
            const link = document.createElement('a');
            link.href = objectUrl;
            link.download = filename;
            document.body.appendChild(link);
            link.click();
            link.remove();
            // Give mobile browsers time to start reading the download.
            setTimeout(() => URL.revokeObjectURL(objectUrl), 60000);
        }

        // Snapchat's Creative Kit is the fallback when a phone browser cannot
        // hand files to the share sheet: it deep links into Snapchat with the
        // share page attached (card as sticker, athlete link).
        const SNAP_SDK_ID = 'snapkit-creative-kit-sdk';
        if (!document.getElementById(SNAP_SDK_ID)) {
            const first = document.getElementsByTagName('script')[0];
            const script = document.createElement('script');
            script.id = SNAP_SDK_ID;
            script.src = 'https://sdk.snapkit.com/js/v1/create.js';
            script.async = true;
            first.parentNode.insertBefore(script, first);
        }
        const snapAnchor = document.getElementById('snapchat-share-anchor');
        const snapButtons = new Map();
        function snapKitButton(url) {
            if (snapButtons.has(url)) return snapButtons.get(url);
            const kit = window.snap && window.snap.creativekit;
            const init = kit && (kit.initalizeShareButtons || kit.initializeShareButtons);
            if (typeof init !== 'function') return null;
            const node = document.createElement('div');
            node.className = 'snapchat-share-button';
            node.setAttribute('data-share-url', url);
            snapAnchor.appendChild(node);
            init([node]);
            snapButtons.set(url, node);
            return node;
        }
        window.snapKitInit = () => {};

        // Desktop hand-off: a QR code straight to this card's one-tap share page.
        const handoff = document.getElementById('athlete-card-handoff');
        const handoffQr = document.getElementById('athlete-card-handoff-qr');
        const handoffLink = document.getElementById('athlete-card-handoff-link');
        const handoffText = document.getElementById('athlete-card-handoff-text');
        function showHandoff(platform, url) {
            const tap = platform === 'Instagram' ? 'Add to Instagram Story' : 'Send to Snapchat';
            handoffText.textContent = `${platform} stories can only be posted from the app. Scan this with your phone's camera, then tap "${tap}".`;
            handoffLink.href = url;
            try {
                const code = qrcode(0, 'M');
                code.addData(url);
                code.make();
                handoffQr.innerHTML = code.createSvgTag({cellSize: 4, margin: 8, scalable: true});
            } catch (error) {
                console.warn('QR code failed', error);
                handoffQr.textContent = url;
            }
            if (typeof handoff.showModal === 'function') handoff.showModal();
            else window.open(url, '_blank', 'noopener');
        }

        const shareToApp = async platform => {
            const card = cards[selectedCard];
            const shareUrl = card.share_url[design];
            if (sharingImage) return;
            sharingImage = true;
            updateImageButtons();
            try {
                let image = cardImages.get(imageKey(selectedCard));
                if (isMobile && !image?.file) {
                    // The image is usually prefetched; if a tap beats it, wait
                    // for it rather than bouncing to another page. The share
                    // sheet still opens inside the browser's activation window.
                    setStatus('Getting the card ready...');
                    await prepareCardImage(selectedCard);
                    image = cardImages.get(imageKey(selectedCard));
                }
                const canShareFile = Boolean(isMobile && image?.file && navigator.share && navigator.canShare
                    && navigator.canShare({files: [image.file]}));
                if (canShareFile) {
                    // The share sheet hands the image straight to the app; the
                    // story composer is the next tap. Snapchat and Instagram both
                    // take images this way on iPhone and Android.
                    await navigator.share({files: [image.file], title: `${name} - Track Insights`});
                    setStatus(`Pick ${platform} in the sheet, then ${platform === 'Instagram' ? 'Your Story' : 'Story'} to post it.`);
                    return;
                }
                if (isMobile && platform === 'Snapchat' && !usesPhoto()) {
                    const kitButton = /^https:/.test(shareUrl) ? snapKitButton(shareUrl) : null;
                    if (kitButton) {
                        // Snap's handler lives on its own button inside this node.
                        const target = kitButton.querySelector('button, a, [role="button"]') || kitButton;
                        target.click();
                        setStatus('Opening Snapchat with your card.');
                        return;
                    }
                }
                if (isMobile) {
                    window.location.href = shareUrl;
                    return;
                }
                if (usesPhoto()) {
                    setStatus(`Your photo stays on this computer, so download the card and post it to ${platform} from your phone.`);
                    return;
                }
                showHandoff(platform, shareUrl);
                setStatus(`Scan the code with your phone to post the card to ${platform}.`);
            } catch (error) {
                if (error.name === 'AbortError') {
                    setStatus('Sharing canceled.');
                    return;
                }
                console.warn('Share failed', error);
                setStatus(error.name === 'NotAllowedError'
                    ? `Tap ${platform} again to open the share sheet.`
                    : `Unable to hand the card to ${platform}. Use Download and share it from your photos.`);
            } finally {
                sharingImage = false;
                updateImageButtons();
            }
        };
        document.getElementById('athlete-card-instagram').addEventListener('click', () => shareToApp('Instagram'));
        document.getElementById('athlete-card-snapchat').addEventListener('click', () => shareToApp('Snapchat'));

        function showPhotoSave(image) {
            const objectUrl = URL.createObjectURL(image.blob);
            const dialog = document.createElement('dialog');
            dialog.className = 'athlete-photo-save';
            dialog.setAttribute('aria-labelledby', 'athlete-photo-save-title');
            dialog.innerHTML = '<form method="dialog"><h2 id="athlete-photo-save-title">Add to Photos</h2>'
                + '<p>Touch and hold the card, then choose Save Image, Save to Photos, or Download image. The option depends on your browser.</p>'
                + '<button class="btn btn-primary" type="submit">Done</button></form>';
            const preview = document.createElement('img');
            preview.src = objectUrl;
            preview.alt = cardLabel(cards[selectedCard]);
            dialog.appendChild(preview);
            dialog.addEventListener('close', () => {
                URL.revokeObjectURL(objectUrl);
                dialog.remove();
            }, {once: true});
            document.body.appendChild(dialog);
            dialog.showModal();
            setStatus('Touch and hold the full-size card to save it to your photos.');
        }

        const saveToPhotos = image => {
            // The share sheet is the only road from a web page into the photo
            // library; a download link always lands in Files. It must be called
            // straight from the tap, with no await before it.
            const canShareFile = Boolean(isMobile && image?.file && navigator.share && navigator.canShare
                && navigator.canShare({files: [image.file]}));
            if (!canShareFile) return false;
            navigator.share({files: [image.file], title: `${name} - Track Insights`}).catch(error => {
                if (error.name === 'AbortError') { setStatus('Saving canceled.'); return; }
                console.warn('Share sheet failed', error);
                showPhotoSave(image);
            });
            setStatus('Tap Save Image in the sheet to add the card to your Photos.');
            return true;
        };

        downloadButton.addEventListener('click', () => {
            const image = cardImages.get(imageKey(selectedCard));
            if (!image?.blob) return;
            if (saveToPhotos(image)) return;
            if (isMobile) { showPhotoSave(image); return; }
            try {
                downloadCardImage(image, image.file?.name || cards[selectedCard].download_name[design]);
                setStatus('Athlete card downloaded.');
            } catch {
                setStatus('Unable to download the card. Please try again.');
            }
        });
    }

    const stageConfigs = {
        sectional: {title: 'Sectionals'},
        regional: {title: 'Regionals'},
        state: {title: 'State'},
    };

    function createMedalElement(entry) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'medal-button';
        const label = entry.place_label || TI.ordinal(entry.place);
        button.setAttribute('aria-label', `${entry.year || ''} ${entry.event || 'Event'}, ${label}, ${entry.result || 'Qualified'}`);
        const place = Number(entry.place);
        const tone = place === 1 ? 'gold' : place === 2 ? 'silver' : place === 3 ? 'bronze' : 'dark';
        const medalSvg = `<svg viewBox="0 0 64 80" aria-hidden="true" focusable="false">
                <path d="M6 1h52a4 4 0 0 1 4 4v19L43 43H21L2 24V5a4 4 0 0 1 4-4Z" fill="#ff3344"/>
                <path d="M42 1h16a4 4 0 0 1 4 4v19L43 43h-1Z" fill="#df0027"/>
                <path d="M22 1h20v42H22Z" fill="#ffc4c8"/>
                <circle cx="32" cy="54" r="25" class="medal-outer"/>
                <path d="M32 29a25 25 0 0 1 0 50Z" fill="black" opacity=".06"/>
                <circle cx="32" cy="54" r="17.5" class="medal-inner"/>
                <text x="32" y="55" dominant-baseline="middle" text-anchor="middle" class="medal-label">${TI.esc(label)}</text>
            </svg>`;
        button.innerHTML = `<span class="medal-circle medal-${tone}">
            ${medalSvg}</span>
            <span class="medal-details" role="tooltip"><strong>${TI.esc(entry.event || 'Event')}</strong>
            ${TI.esc(entry.year || '')}${entry.is_relay ? ' &middot; Relay' : ''}<br>
            Result: ${TI.esc(entry.result || 'Qualified')}<br>Place: ${TI.esc(label)}</span>`;
        button.addEventListener('mouseenter', () => button.style.zIndex = '40');
        button.addEventListener('mouseleave', () => button.style.zIndex = '');
        button.addEventListener('focus', () => button.style.zIndex = '40');
        button.addEventListener('blur', () => button.style.zIndex = '');
        return button;
    }

    function renderPersonalBests(bests) {
        const container = document.getElementById('personal-bests-container');
        container.style.setProperty('--personal-best-count', Math.max(bests.length, 3));
        container.innerHTML = bests.map(best => {
            const relay = /^(.*?)\s+Relay$/i.exec(best.event);
            const label = relay
                ? `<span class="personal-best-distance">${TI.esc(relay[1])}</span> <span class="personal-best-relay">Relay</span>`
                : TI.esc(best.event);
            return `<div class="personal-best">
            <span class="personal-best-label">${label}</span>
            <span class="personal-best-value">${TI.esc(best.result)}</span>
        </div>`;
        }).join('') || '<p class="dashboard-empty">No playoff bests recorded yet.</p>';
    }

    function renderProgression(eventName, rows, eventType) {
        const fieldEvent = eventType === 'Field' || /jump|vault|throw|shot|discus|javelin/i.test(eventName);
        const yearly = new Map();
        rows.forEach(row => {
            const value = row.result_value;
            if (typeof value !== 'number' || !Number.isFinite(value) || value <= 0 || value >= 9999 || !row.year) return;
            const current = yearly.get(row.year);
            if (!current || (fieldEvent ? value > current.result_value : value < current.result_value)) yearly.set(row.year, row);
        });
        const points = [...yearly.values()].sort((a, b) => a.year - b.year);
        if (points.length < 2) return '';
        const values = points.map(point => point.result_value);
        const low = Math.min(...values), high = Math.max(...values);
        // Round axis steps (seconds for track, inches for field) -- 4:10, 4:15,
        // 4:20 or 20', 22', 24' -- picked so the axis shows 3 to 6 lines.
        const steps = fieldEvent ? [1, 2, 3, 6, 12, 24, 36, 60, 120, 240] : [0.1, 0.2, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120];
        const spread = Math.max(high - low, fieldEvent ? 6 : 0.5);
        const step = steps.find(candidate => spread / candidate <= 4) || steps.at(-1);
        const min = Math.max(0, Math.floor((low - step / 2) / step) * step);
        const max = Math.ceil((high + step / 2) / step) * step;
        const ticks = [];
        for (let value = min; value <= max + step / 1000; value += step) ticks.push(Number(value.toFixed(4)));
        // The first and last years sit well inside the plot, so their centered
        // mark labels never run into the axis labels.
        const x = year => 104 + (year - points[0].year) / (points.at(-1).year - points[0].year) * 252;
        // Up is always better: faster times and longer marks sit higher, as on
        // the site's other charts.
        const y = value => fieldEvent ? 166 - (value - min) / (max - min) * 124 : 42 + (value - min) / (max - min) * 124;
        // The site's one mark format (static/js/ti-utils.js); round axis
        // values drop their ".00".
        const format = value => TI.formatMark(value, fieldEvent);
        const tickLabel = value => format(value).replace(/\.00(?=$|")/, '');
        // The brand crimson, read from its token (an SVG attribute can't use a class).
        const accent = TI.color('primary');
        return `<svg class="progression-chart" viewBox="0 0 420 220" role="img" aria-label="${TI.esc(eventName)} yearly best playoff progression">
            <title>${TI.esc(eventName)} progression</title>
            <desc>${TI.esc(points.map(point => `${point.year}: ${format(point.result_value)}`).join('; '))}</desc>
            ${ticks.map(value => `<line x1="60" x2="400" y1="${y(value)}" y2="${y(value)}"/><text x="53" y="${y(value) + 4}" text-anchor="end">${tickLabel(value)}</text>`).join('')}
            <text transform="translate(13 105) rotate(-90)" text-anchor="middle">${fieldEvent ? 'Farther' : 'Faster'} \u2192</text>
            <polyline points="${points.map(point => `${x(point.year)},${y(point.result_value)}`).join(' ')}" fill="none" stroke="${accent}" stroke-width="3" stroke-linejoin="round"/>
            ${points.map((point, index) => `<circle cx="${x(point.year)}" cy="${y(point.result_value)}" r="4.5" fill="${accent}"><title>${TI.esc(`${point.year}: ${format(point.result_value)}`)}</title></circle>
            <text class="point-label" x="${x(point.year)}" y="${y(point.result_value) - (index % 2 ? 13 : 15)}" text-anchor="middle">${TI.esc(format(point.result_value))}</text>`).join('')}
            ${points.filter((point, index) => points.length <= 6 || index % Math.ceil(points.length / 6) === 0 || index === points.length - 1).map(point => `<text x="${x(point.year)}" y="194" text-anchor="middle">${point.year}</text>`).join('')}
        </svg>`;
    }

    function formatRank(rank) {
        return rank && Number.isInteger(rank.rank) && Number.isInteger(rank.total)
            ? `${rank.rank}/${rank.total}` : '\u2014';
    }

    function renderEventFolders(history, bests) {
        const tabs = document.getElementById('event-tabs');
        const panel = document.getElementById('event-panel');
        const events = new Map();
        history.forEach(row => {
            if (!events.has(row.event)) events.set(row.event, []);
            ['state', 'regional', 'sectional'].forEach(stage => {
                if (row[stage]) events.get(row.event).push({...row[stage], year: row.year});
            });
        });
        // Include personal-best events even when there is no playoff history.
        bests.forEach(best => { if (!events.has(best.event)) events.set(best.event, []); });
        const eventOrder = new Map([
            '100 Meters', '100 Hurdles', '110 Hurdles', '4 x 100 Relay',
            '200 Meters', '300 Hurdles', '400 Meters', '4 x 400 Relay',
            '800 Meters', '4 x 800 Relay', '1600 Meters', '3200 Meters',
            'Long Jump', 'High Jump', 'Pole Vault', 'Shot Put', 'Discus',
        ].map((name, index) => [name, index]));
        const names = [...events.keys()].sort((a, b) =>
            (eventOrder.get(a) ?? Infinity) - (eventOrder.get(b) ?? Infinity)
            || a.localeCompare(b));
        tabs.classList.toggle('event-tabs-horizontal', names.length <= 2);
        if (!names.length) {
            tabs.hidden = true;
            panel.innerHTML = '<p class="dashboard-empty">No event results recorded yet.</p>';
            return;
        }
        const activate = index => {
            [...tabs.children].forEach((tab, tabIndex) => {
                tab.setAttribute('aria-selected', String(index === tabIndex));
                tab.tabIndex = names.length > 1 && index === tabIndex ? 0 : -1;
            });
            const name = names[index];
            panel.setAttribute('aria-labelledby', `event-tab-${index}`);
            const rows = events.get(name).sort((a, b) => b.year - a.year);
            const type = bests.find(best => best.event === name)?.event_type;
            const progression = renderProgression(name, rows, type);
            // Class rank for individual events only: a relay team has no class year.
            const showClassRank = !/relay/i.test(name);
            panel.innerHTML = `<div class="event-columns${progression ? '' : ' event-columns-results-only'}">
                <div class="event-results"><h3 class="ti-card-title">${TI.esc(name)} Results</h3>
                ${rows.length ? `<div class="event-table-scroll"><table><thead><tr class="ti-thead"><th scope="col">Year</th><th scope="col">Meet</th><th scope="col">${type === 'Field' || /jump|vault|throw|shot|discus/i.test(name) ? 'Mark' : 'Time'}</th><th scope="col">Place</th><th scope="col" title="Statewide rank for this event, year, gender and meet round">State Rank</th>${showClassRank ? '<th scope="col" title="Statewide rank among athletes in the same grade for this event, year, gender and meet round">Class Rank</th>' : ''}</tr></thead><tbody>
                ${rows.map(row => `<tr><td>${TI.esc(row.year)}</td><td>${TI.meetTag(row.meet_type)}${row.result_type === 'Prelim' ? ' <span class="prelim-marker" title="Prelim result only; no final recorded">(P)</span>' : ''}</td><td>${TI.esc(row.result || '\u2014')}</td><td>${TI.ordinal(row.place)}</td><td>${formatRank(row.state_rank)}</td>${showClassRank ? `<td title="${TI.esc(row.class_rank?.grade || '')}">${formatRank(row.class_rank)}</td>` : ''}</tr>`).join('')}
                </tbody></table></div>` : '<p class="dashboard-empty">No playoff results recorded for this event.</p>'}</div>
                ${progression ? `<div class="event-progression"><h3 class="ti-card-title">${TI.esc(name)} Progression</h3>${progression}</div>` : ''}
            </div>`;
        };
        names.forEach((name, index) => {
            const tab = document.createElement('button');
            tab.type = 'button';
            tab.disabled = names.length === 1;
            tab.id = `event-tab-${index}`;
            tab.className = 'event-tab';
            tab.setAttribute('role', 'tab');
            tab.setAttribute('aria-controls', 'event-panel');
            tab.textContent = name;
            tab.setAttribute('aria-label', name);
            tab.addEventListener('click', () => activate(index));
            tab.addEventListener('keydown', event => {
                let next;
                if (event.key === 'ArrowRight') next = (index + 1) % names.length;
                if (event.key === 'ArrowLeft') next = (index - 1 + names.length) % names.length;
                if (event.key === 'Home') next = 0;
                if (event.key === 'End') next = names.length - 1;
                if (next === undefined) return;
                event.preventDefault();
                activate(next);
                tabs.children[next].focus();
                tabs.children[next].scrollIntoView({block: 'nearest', inline: 'nearest'});
            });
            tabs.appendChild(tab);
        });
        const mobileTabs = window.matchMedia('(max-width: 767px)');
        const updateTabLabels = () => {
            [...tabs.children].forEach((tab, index) => {
                tab.textContent = mobileTabs.matches
                    ? names[index].replace(/\bMeters\b/gi, '').replace(/\s+/g, ' ').trim()
                    : names[index];
            });
        };
        mobileTabs.addEventListener('change', updateTabLabels);
        updateTabLabels();
        activate(0);
    }

    // Both requests start now, side by side: the cards no longer wait for the
    // dashboard to arrive and render. The cards' request settles on its own
    // (a failure just means no cards), so a slow card query or a rendering
    // problem never holds up or hides the rest of the page.
    const cardsRequest = TI.fetchJSON(`/api/athletes/${athleteId}/cards`).catch(error => {
        console.warn('Unable to load athlete cards:', error);
        return null;
    });

    try {
        const data = await TI.fetchJSON(`/api/athletes/${athleteId}/dashboard`);

        // Hide loading, show content
        loadingState.classList.add('hidden');
        dashboardContent.classList.remove('hidden');

        // Populate athlete info
        document.getElementById('athlete-name').textContent = data.athlete.full_name;
        const schoolEl = document.getElementById('athlete-school');
        if (data.athlete.school && data.athlete.school_id) {
            schoolEl.textContent = data.athlete.school;
            schoolEl.href = `/school-dashboard/${data.athlete.school_id}`;
        } else {
            schoolEl.textContent = data.athlete.school || 'No school';
            schoolEl.removeAttribute('href');
            schoolEl.style.textDecoration = 'none';
            schoolEl.style.cursor = 'default';
        }

        // Show school logo if available
        if (data.athlete.logo_url) {
            const logoImg = document.getElementById('school-logo');
            const logoContainer = document.getElementById('school-logo-container');
            const logoLink = document.getElementById('school-logo-link');
            logoImg.src = data.athlete.logo_url;
            logoImg.alt = (data.athlete.school || 'School') + ' logo';
            if (data.athlete.school_id) {
                logoLink.href = `/school-dashboard/${data.athlete.school_id}`;
            } else {
                logoLink.removeAttribute('href');
                logoLink.style.cursor = 'default';
            }
            logoContainer.classList.remove('hidden');
        }

        // Set gender badge
        const genderBadge = document.getElementById('athlete-gender');
        if (data.athlete.gender) {
            const genderText = data.athlete.gender === 'M' ? 'Boys' : data.athlete.gender === 'F' ? 'Girls' : data.athlete.gender;
            // The site's Boys / Girls colors (the boys / girls tokens).
            const genderTone = genderText === 'Boys' ? 'border-boys text-boys'
                : genderText === 'Girls' ? 'border-girls text-girls'
                    : 'border-base-300 text-muted';
            const genderClass = `font-bold px-2 py-0.5 border-2 rounded-full ${genderTone}`;
            genderBadge.textContent = genderText;
            genderBadge.className = genderClass;
        } else {
            genderBadge.classList.add('hidden');
        }

        // Set class year badge
        const classBadge = document.getElementById('athlete-class');
        if (data.athlete.graduation_year) {
            classBadge.textContent = `Class of ${data.athlete.graduation_year}`;
        } else {
            classBadge.classList.add('hidden');
        }

        // Populate badges
        const badgesContainer = document.getElementById('badges-container');
        badgesContainer.innerHTML = '';

        const badgeStages = ['sectional', 'regional', 'state'];
        badgeStages.forEach(stageKey => {
            const stageData = data.badges[stageKey];
            const config = stageConfigs[stageKey];

            const badgeCard = document.createElement('div');
            badgeCard.className = 'achievement-card';


            badgeCard.innerHTML = `
                    <div class="flex flex-wrap items-center gap-3 justify-between">
                        <div>
                            <h3 class="ti-card-title">${config.title}</h3>
                        </div>
                    </div>
                    <div class="medal-grid" data-stage-medals="${stageKey}"></div>
                `;

            const medalWrap = badgeCard.querySelector(`[data-stage-medals="${stageKey}"]`);
            if (stageData?.entries?.length) {
                stageData.entries.filter(entry => Number(entry.place) > 0).forEach(entry => {
                    medalWrap.appendChild(createMedalElement(entry));
                });
            }

            badgesContainer.appendChild(badgeCard);
        });

        renderPersonalBests(data.personal_bests || []);
        renderEventFolders(data.playoff_history || [], data.personal_bests || []);

        // The cards (requested above, alongside the dashboard) go in last.
        const cardsPayload = await cardsRequest;
        initializeAthleteCard(data.athlete, cardsPayload?.cards || [], cardsPayload?.problem || null);

    } catch (error) {
        console.error('Error loading athlete data:', error);
        loadingState.classList.add('hidden');
        dashboardContent.classList.add('hidden');
        errorState.classList.remove('hidden');
    }
});
