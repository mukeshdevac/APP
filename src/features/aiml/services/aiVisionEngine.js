import jsQR from 'jsqr';

const MP_WASM_URL = 'https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@0.10.14/wasm';
const MODEL_URLS = {
    face: 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task',
    hand: 'https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task',
    object: 'https://storage.googleapis.com/mediapipe-models/object_detector/efficientdet_lite0/int8/1/efficientdet_lite0.tflite',
};

const COLOR_THRESHOLDS = [
    { name: 'RED', test: (h, s, v) => v > 45 && s > 75 && (h < 12 || h >= 340) },
    { name: 'ORANGE', test: (h, s, v) => v > 55 && s > 85 && h >= 12 && h < 34 },
    { name: 'YELLOW', test: (h, s, v) => v > 65 && s > 75 && h >= 34 && h < 70 },
    { name: 'GREEN', test: (h, s, v) => v > 40 && s > 60 && h >= 70 && h < 165 },
    { name: 'CYAN', test: (h, s, v) => v > 50 && s > 60 && h >= 165 && h < 200 },
    { name: 'BLUE', test: (h, s, v) => v > 40 && s > 65 && h >= 200 && h < 260 },
    { name: 'PURPLE', test: (h, s, v) => v > 40 && s > 55 && h >= 260 && h < 315 },
    { name: 'MAGENTA', test: (h, s, v) => v > 50 && s > 65 && h >= 315 && h < 340 },
];

function rgbToHsv(r, g, b) {
    const rn = r / 255, gn = g / 255, bn = b / 255;
    const max = Math.max(rn, gn, bn), min = Math.min(rn, gn, bn);
    const d = max - min;
    let h = 0;
    if (d !== 0) {
        if (max === rn) h = ((gn - bn) / d) % 6;
        else if (max === gn) h = (bn - rn) / d + 2;
        else h = (rn - gn) / d + 4;
        h = Math.round(h * 60);
        if (h < 0) h += 360;
    }
    const s = max === 0 ? 0 : Math.round((d / max) * 255);
    const v = Math.round(max * 255);
    return [h, s, v];
}

function classifyColor(r, g, b) {
    const [h, s, v] = rgbToHsv(r, g, b);
    if (v < 42) return 'BLACK';
    if (s < 38 && v > 175) return 'WHITE';
    if (s < 38) return 'GRAY';
    for (const c of COLOR_THRESHOLDS) {
        if (c.test(h, s, v)) return c.name;
    }
    return 'UNKNOWN';
}

function countHandFingers(lm, handednessLabel = 'Right') {
    if (!lm || lm.length < 21) return { count: 0, gesture: 'NONE', palmSide: 'NONE' };
    const wrist = lm[0];
    const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
    const thumbOpen = dist(lm[4], lm[17]) > dist(lm[3], lm[17]) * 1.15;
    const idx = lm[8].y < lm[6].y;
    const mid = lm[12].y < lm[10].y;
    const ring = lm[16].y < lm[14].y;
    const pinky = lm[20].y < lm[18].y;
    const count = (thumbOpen ? 1 : 0) + (idx ? 1 : 0) + (mid ? 1 : 0) + (ring ? 1 : 0) + (pinky ? 1 : 0);

    // 2D cross product of wrist->index_mcp and wrist->pinky_mcp determines facing side
    const ax = lm[5].x - wrist.x, ay = lm[5].y - wrist.y;
    const bx = lm[17].x - wrist.x, by = lm[17].y - wrist.y;
    const cross = ax * by - ay * bx;
    const isInner = handednessLabel === 'Left' ? cross > 0 : cross < 0;
    const palmSide = isInner ? 'INNER_PALM' : 'OUTER_PALM';

    let gesture = 'CUSTOM';
    if (count === 0) gesture = 'FIST';
    else if (count === 5) gesture = 'OPEN';
    else if (thumbOpen && !idx && !mid && !ring && !pinky) {
        gesture = lm[4].y < wrist.y ? 'THUMBS_UP' : 'THUMBS_DOWN';
    } else if (idx && mid && !ring && !pinky) gesture = 'PEACE';
    else if (idx && !mid && !ring && !pinky) gesture = 'POINT';

    return { count, gesture, palmSide };
}

function parseEmotionAndEyes(faceResult) {
    const lm = faceResult?.faceLandmarks?.[0];
    if (!lm) return { count: 0, emotion: 'NONE', eye: 'NONE', x: 50, y: 50 };

    const nose = lm[1] || { x: 0.5, y: 0.5 };
    const x = Math.round((1 - nose.x) * 100);
    const y = Math.round(nose.y * 100);

    const shapes = faceResult?.faceBlendshapes?.[0]?.categories || [];
    const score = (name) => shapes.find((c) => c.categoryName === name)?.score || 0;

    const smile = (score('mouthSmileLeft') + score('mouthSmileRight')) / 2;
    const jawOpen = score('jawOpen');
    const frown = (score('mouthFrownLeft') + score('mouthFrownRight')) / 2;
    const browDown = (score('browDownLeft') + score('browDownRight')) / 2;
    const blinkL = score('eyeBlinkLeft');
    const blinkR = score('eyeBlinkRight');
    const lookOutL = score('eyeLookOutLeft');
    const lookOutR = score('eyeLookOutRight');

    let emotion = 'NEUTRAL';
    if (smile > 0.42) emotion = 'HAPPY';
    else if (jawOpen > 0.45) emotion = 'SURPRISED';
    else if (browDown > 0.45) emotion = 'ANGRY';
    else if (frown > 0.35) emotion = 'SAD';

    let eye = 'OPEN';
    if (blinkL > 0.55 && blinkR > 0.55) eye = 'BLINK';
    else if (lookOutR > 0.45) eye = 'LEFT';
    else if (lookOutL > 0.45) eye = 'RIGHT';

    return { count: faceResult.faceLandmarks.length, emotion, eye, x, y };
}

class AIVisionEngine {
    constructor() {
        this.state = {
            faceCount: 0,
            faceEmotion: 'NONE',
            faceX: 50,
            faceY: 50,
            eyeState: 'NONE',
            fingerCount: 0,
            handGesture: 'NONE',
            palmSide: 'NONE',
            handX: 50,
            handY: 50,
            objectLabel: 'NONE',
            objectCount: 0,
            objectX: 50,
            objectY: 50,
            qrText: '',
            ocrText: '',
            colorName: 'UNKNOWN',
            voiceCommand: '',
            lastSpokenText: '',
        };
        this.activeTasks = new Set();
        this._models = {};
        this._loading = {};
        this._busy = false;
        this._lastInferAt = 0;
        this._lastOcrAt = 0;
        this._ocrBusy = false;
        this._ocrWorker = null;
        this._barcodeDetector = typeof window !== 'undefined' && 'BarcodeDetector' in window
            ? new window.BarcodeDetector({ formats: ['qr_code'] })
            : null;
        this._workCanvas = typeof document !== 'undefined' ? document.createElement('canvas') : null;
        if (this._workCanvas) {
            this._workCanvas.width = 320;
            this._workCanvas.height = 240;
        }
        this._recognition = null;
        this.onStatus = null;
    }

    setActiveTasks(tasks) {
        this.activeTasks = new Set(tasks);
    }

    async preloadActiveModels() {
        const promises = [];
        if (this.activeTasks.has('face')) promises.push(this._getFaceLandmarker());
        if (this.activeTasks.has('hand')) promises.push(this._getHandLandmarker());
        if (this.activeTasks.has('object')) promises.push(this._getObjectDetector());
        if (this.activeTasks.has('ocr')) promises.push(this._getOcrWorker());
        await Promise.all(promises);
    }

    async _getVisionFileset() {
        if (!this._filesetPromise) {
            this._filesetPromise = (async () => {
                const { FilesetResolver } = await import('@mediapipe/tasks-vision');
                return FilesetResolver.forVisionTasks(MP_WASM_URL);
            })();
        }
        return this._filesetPromise;
    }

    async _loadMediaPipe(key, factory) {
        if (this._models[key]) return this._models[key];
        if (this._loading[key]) return this._loading[key];
        this._loading[key] = (async () => {
            if (this.onStatus) this.onStatus(`Loading ${key} model...`);
            const vision = await this._getVisionFileset();
            const instance = await factory(vision);
            this._models[key] = instance;
            if (this.onStatus) this.onStatus('AI Ready');
            return instance;
        })();
        return this._loading[key];
    }

    _getFaceLandmarker() {
        return this._loadMediaPipe('face', async (vision) => {
            const { FaceLandmarker } = await import('@mediapipe/tasks-vision');
            return FaceLandmarker.createFromOptions(vision, {
                baseOptions: { modelAssetPath: MODEL_URLS.face, delegate: 'GPU' },
                runningMode: 'VIDEO',
                numFaces: 1,
                outputFaceBlendshapes: true,
            });
        });
    }

    _getHandLandmarker() {
        return this._loadMediaPipe('hand', async (vision) => {
            const { HandLandmarker } = await import('@mediapipe/tasks-vision');
            return HandLandmarker.createFromOptions(vision, {
                baseOptions: { modelAssetPath: MODEL_URLS.hand, delegate: 'GPU' },
                runningMode: 'VIDEO',
                numHands: 1,
            });
        });
    }

    _getObjectDetector() {
        return this._loadMediaPipe('object', async (vision) => {
            const { ObjectDetector } = await import('@mediapipe/tasks-vision');
            return ObjectDetector.createFromOptions(vision, {
                baseOptions: { modelAssetPath: MODEL_URLS.object, delegate: 'GPU' },
                runningMode: 'VIDEO',
                maxResults: 3,
                scoreThreshold: 0.45,
            });
        });
    }

    async _getOcrWorker() {
        if (this._ocrWorker) return this._ocrWorker;
        if (!this._loading.ocr) {
            this._loading.ocr = (async () => {
                if (this.onStatus) this.onStatus('Loading OCR engine...');
                const { createWorker } = await import('tesseract.js');
                const worker = await createWorker('eng');
                this._ocrWorker = worker;
                if (this.onStatus) this.onStatus('AI Ready');
                return worker;
            })();
        }
        return this._loading.ocr;
    }

    startVoice() {
        const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SR || this._recognition) return;
        const rec = new SR();
        rec.continuous = true;
        rec.interimResults = true;
        rec.lang = 'en-US';
        rec.onresult = (e) => {
            const last = e.results[e.results.length - 1];
            if (last?.[0]?.transcript) {
                this.state.voiceCommand = last[0].transcript.trim().toLowerCase();
            }
        };
        rec.onend = () => {
            if (this._recognition) {
                try { this._recognition.start(); } catch { /* ignore restart */ }
            }
        };
        try {
            rec.start();
            this._recognition = rec;
        } catch { /* ignore permission/busy */ }
    }

    stopVoice() {
        if (this._recognition) {
            const rec = this._recognition;
            this._recognition = null;
            try { rec.stop(); } catch { /* ignore */ }
        }
    }

    speak(text) {
        if (!window.speechSynthesis || !text) return;
        const msg = String(text);
        this.state.lastSpokenText = msg;
        const u = new SpeechSynthesisUtterance(msg);
        u.rate = 1.05;
        window.speechSynthesis.cancel();
        window.speechSynthesis.speak(u);
    }

    async processFrame(videoEl, overlayCanvas) {
        if (!videoEl || videoEl.readyState < 2 || !this._workCanvas) return;
        const now = performance.now();
        if (this._busy || now - this._lastInferAt < 80) return;
        this._busy = true;
        this._lastInferAt = now;

        try {
            const w = 320, h = 240;
            const ctx = this._workCanvas.getContext('2d', { willReadFrequently: true });
            ctx.drawImage(videoEl, 0, 0, w, h);

            const ov = overlayCanvas ? overlayCanvas.getContext('2d') : null;
            if (ov) ov.clearRect(0, 0, overlayCanvas.width, overlayCanvas.height);

            if (this.activeTasks.has('color')) {
                const box = 36;
                const img = ctx.getImageData((w - box) >> 1, (h - box) >> 1, box, box).data;
                let r = 0, g = 0, b = 0;
                const pxCount = img.length / 4;
                for (let i = 0; i < img.length; i += 4) {
                    r += img[i]; g += img[i + 1]; b += img[i + 2];
                }
                this.state.colorName = classifyColor(r / pxCount, g / pxCount, b / pxCount);
                if (ov) {
                    const sx = overlayCanvas.width / w, sy = overlayCanvas.height / h;
                    ov.strokeStyle = '#EC4899';
                    ov.lineWidth = 2;
                    ov.strokeRect(((w - box) >> 1) * sx, ((h - box) >> 1) * sy, box * sx, box * sy);
                }
            }

            if (this.activeTasks.has('qr')) {
                let code = '';
                if (this._barcodeDetector) {
                    const hits = await this._barcodeDetector.detect(this._workCanvas);
                    if (hits?.[0]?.rawValue) code = hits[0].rawValue;
                } else {
                    const frame = ctx.getImageData(0, 0, w, h);
                    const qr = jsQR(frame.data, w, h, { inversionAttempts: 'dontInvert' });
                    if (qr?.data) code = qr.data;
                }
                this.state.qrText = code;
            }

            if (this.activeTasks.has('face') && this._models.face) {
                const res = this._models.face.detectForVideo(this._workCanvas, now);
                const parsed = parseEmotionAndEyes(res);
                this.state.faceCount = parsed.count;
                this.state.faceEmotion = parsed.emotion;
                this.state.eyeState = parsed.eye;
                this.state.faceX = parsed.x;
                this.state.faceY = parsed.y;
                if (ov && res?.faceLandmarks?.[0]) {
                    ov.fillStyle = '#38BDF8';
                    for (let i = 0; i < res.faceLandmarks[0].length; i += 12) {
                        const p = res.faceLandmarks[0][i];
                        ov.fillRect(p.x * overlayCanvas.width - 1.5, p.y * overlayCanvas.height - 1.5, 3, 3);
                    }
                }
            }

            if (this.activeTasks.has('hand') && this._models.hand) {
                const res = this._models.hand.detectForVideo(this._workCanvas, now);
                const lm = res?.landmarks?.[0];
                const handedness = res?.handedness?.[0]?.[0]?.categoryName
                    || res?.handednesses?.[0]?.[0]?.categoryName
                    || 'Right';
                if (lm) {
                    const { count, gesture, palmSide } = countHandFingers(lm, handedness);
                    this.state.fingerCount = count;
                    this.state.handGesture = gesture;
                    this.state.palmSide = palmSide;
                    this.state.handX = Math.round((1 - lm[9].x) * 100);
                    this.state.handY = Math.round(lm[9].y * 100);
                    if (ov) {
                        ov.fillStyle = '#22C55E';
                        for (const p of lm) {
                            ov.beginPath();
                            ov.arc(p.x * overlayCanvas.width, p.y * overlayCanvas.height, 3, 0, Math.PI * 2);
                            ov.fill();
                        }
                    }
                } else {
                    this.state.fingerCount = 0;
                    this.state.handGesture = 'NONE';
                    this.state.palmSide = 'NONE';
                }
            }

            if (this.activeTasks.has('object') && this._models.object) {
                const res = this._models.object.detectForVideo(this._workCanvas, now);
                const dets = res?.detections || [];
                this.state.objectCount = dets.length;
                if (dets[0]) {
                    const cat = dets[0].categories?.[0]?.categoryName || 'UNKNOWN';
                    const bb = dets[0].boundingBox;
                    this.state.objectLabel = cat.toUpperCase();
                    if (bb) {
                        this.state.objectX = Math.round((1 - (bb.originX + bb.width / 2) / w) * 100);
                        this.state.objectY = Math.round(((bb.originY + bb.height / 2) / h) * 100);
                        if (ov) {
                            const sx = overlayCanvas.width / w, sy = overlayCanvas.height / h;
                            ov.strokeStyle = '#F59E0B';
                            ov.lineWidth = 2;
                            ov.strokeRect(bb.originX * sx, bb.originY * sy, bb.width * sx, bb.height * sy);
                        }
                    }
                } else {
                    this.state.objectLabel = 'NONE';
                }
            }

            if (this.activeTasks.has('ocr') && this._ocrWorker && !this._ocrBusy && now - this._lastOcrAt > 1200) {
                this._lastOcrAt = now;
                this._ocrBusy = true;
                this._ocrWorker.recognize(this._workCanvas)
                    .then(({ data }) => { this.state.ocrText = (data?.text || '').trim(); })
                    .catch(() => {})
                    .finally(() => { this._ocrBusy = false; });
            }
        } catch {
            // Keep video loop resilient
        } finally {
            this._busy = false;
        }
    }
}

export const aiVisionEngine = new AIVisionEngine();
