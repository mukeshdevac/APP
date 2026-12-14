import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Camera, Mic, Sparkles, Square, Play, RefreshCw, Cpu } from 'lucide-react';
import { aiVisionEngine } from '../services/aiVisionEngine';

const VISION_TASKS = ['face', 'hand', 'object', 'qr', 'ocr', 'color'];

const AIMLStudioPanel = ({ isRunning, activeTasks = [], onRunAI, onStopAI }) => {
    const videoRef = useRef(null);
    const canvasRef = useRef(null);
    const voiceCanvasRef = useRef(null);
    const streamRef = useRef(null);
    const rafRef = useRef(null);
    const [facingMode, setFacingMode] = useState('user');
    const [status, setStatus] = useState('AI Standby');
    const [snapshot, setSnapshot] = useState(aiVisionEngine.state);

    const hasVision = useMemo(
        () => activeTasks.some((t) => VISION_TASKS.includes(t)),
        [activeTasks]
    );
    const hasVoice = useMemo(
        () => activeTasks.includes('voice') || activeTasks.includes('speak'),
        [activeTasks]
    );

    useEffect(() => {
        aiVisionEngine.onStatus = (msg) => setStatus(msg);
        return () => { aiVisionEngine.onStatus = null; };
    }, []);

    // Only start webcam when camera/vision blocks are used
    useEffect(() => {
        if (!hasVision) {
            if (streamRef.current) {
                streamRef.current.getTracks().forEach((t) => t.stop());
                streamRef.current = null;
            }
            return;
        }
        let cancelled = false;
        const startCamera = async () => {
            try {
                if (streamRef.current) {
                    streamRef.current.getTracks().forEach((t) => t.stop());
                }
                const stream = await navigator.mediaDevices.getUserMedia({
                    video: { facingMode, width: { ideal: 480 }, height: { ideal: 360 } },
                    audio: false,
                });
                if (cancelled) {
                    stream.getTracks().forEach((t) => t.stop());
                    return;
                }
                streamRef.current = stream;
                if (videoRef.current) {
                    videoRef.current.srcObject = stream;
                    await videoRef.current.play();
                    setStatus('Camera Ready');
                }
            } catch (err) {
                setStatus('Camera Error: ' + (err?.message || 'Denied'));
            }
        };
        startCamera();
        return () => {
            cancelled = true;
            if (streamRef.current) {
                streamRef.current.getTracks().forEach((t) => t.stop());
                streamRef.current = null;
            }
        };
    }, [hasVision, facingMode]);

    // Vision inference loop (only active when hasVision)
    useEffect(() => {
        let active = true;
        const loop = async () => {
            if (!active) return;
            if (hasVision) {
                await aiVisionEngine.processFrame(videoRef.current, canvasRef.current);
            }
            setSnapshot({ ...aiVisionEngine.state });
            rafRef.current = requestAnimationFrame(loop);
        };
        rafRef.current = requestAnimationFrame(loop);
        return () => {
            active = false;
            if (rafRef.current) cancelAnimationFrame(rafRef.current);
        };
    }, [hasVision]);

    // Apple-style decibel voice waveform visualizer (only when hasVoice)
    useEffect(() => {
        if (!hasVoice) return;
        let active = true;
        let audioCtx = null;
        let analyser = null;
        let micStream = null;
        let dataArr = null;

        const initMic = async () => {
            if (!activeTasks.includes('voice') || !isRunning) return;
            try {
                micStream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
                if (!active) {
                    micStream.getTracks().forEach((t) => t.stop());
                    return;
                }
                const AudioCtx = window.AudioContext || window.webkitAudioContext;
                audioCtx = new AudioCtx();
                const src = audioCtx.createMediaStreamSource(micStream);
                analyser = audioCtx.createAnalyser();
                analyser.fftSize = 64;
                src.connect(analyser);
                dataArr = new Uint8Array(analyser.frequencyBinCount);
            } catch {
                // Fallback to animated pulse if mic analyser unavailable
            }
        };
        initMic();

        let animId = null;
        let smoothEnergy = 0.08;
        const draw = () => {
            if (!active) return;
            const canvas = voiceCanvasRef.current;
            if (canvas) {
                const ctx = canvas.getContext('2d');
                const w = canvas.width;
                const h = canvas.height;
                const midY = h / 2;
                ctx.clearRect(0, 0, w, h);

                if (analyser && dataArr) analyser.getByteFrequencyData(dataArr);
                const t = performance.now() / 1000;

                // Compute overall voice energy for fluid Siri-style wave scaling
                let avg = 0;
                if (isRunning && analyser && dataArr) {
                    for (let k = 0; k < dataArr.length; k++) avg += dataArr[k];
                    avg = avg / (dataArr.length * 255);
                } else if (isRunning) {
                    avg = 0.32 + 0.25 * Math.sin(t * 4.5) * Math.cos(t * 2.3);
                } else {
                    avg = 0.06;
                }
                smoothEnergy += (avg - smoothEnergy) * 0.22;

                // Layer 1: Vibrant additive-blended Siri-style harmonic ribbons
                const waves = [
                    { color: 'rgba(34, 211, 238, 0.72)', glow: '#22D3EE', freq: 2.2, speed: 4.2, amp: 0.95, phase: 0 },
                    { color: 'rgba(168, 85, 247, 0.75)', glow: '#A855F7', freq: 3.1, speed: -3.4, amp: 0.85, phase: 2.1 },
                    { color: 'rgba(244, 63, 94, 0.68)', glow: '#F43F5E', freq: 1.7, speed: 2.8, amp: 0.75, phase: 4.2 },
                ];
                ctx.save();
                ctx.globalCompositeOperation = 'lighter';
                for (const wave of waves) {
                    ctx.beginPath();
                    ctx.lineWidth = isRunning ? 3 : 1.5;
                    ctx.strokeStyle = wave.color;
                    ctx.shadowColor = wave.glow;
                    ctx.shadowBlur = isRunning ? 14 : 4;
                    for (let x = 0; x <= w; x += 6) {
                        const nx = x / w;
                        const envelope = Math.sin(nx * Math.PI); // Taper smoothly at edges
                        const yOff =
                            Math.sin(nx * Math.PI * wave.freq * 2 + t * wave.speed + wave.phase) *
                            envelope *
                            (midY * 0.82) *
                            Math.min(1, Math.max(0.1, smoothEnergy * 1.9)) *
                            wave.amp;
                        if (x === 0) ctx.moveTo(x, midY + yOff);
                        else ctx.lineTo(x, midY + yOff);
                    }
                    ctx.stroke();
                }
                ctx.restore();

                // Layer 2: Vibrant glowing spectrum capsule bars
                const bars = 36;
                const gap = w / bars;
                const barW = Math.max(4, gap * 0.46);
                for (let i = 0; i < bars; i++) {
                    const edgeFade = Math.sin(((i + 0.5) / bars) * Math.PI);
                    let level = 0.1;
                    if (isRunning) {
                        if (analyser && dataArr) {
                            const bin = dataArr[i % dataArr.length] / 255;
                            level = Math.max(0.12, bin * (0.65 + 0.35 * edgeFade));
                        } else {
                            level = (0.2 + 0.68 * Math.abs(Math.sin(t * 5.2 + i * 0.42))) * (0.5 + 0.5 * edgeFade);
                        }
                    } else {
                        level = 0.08 + 0.06 * Math.sin(t * 2 + i * 0.3) * edgeFade;
                    }
                    const barH = Math.max(6, level * (h - 16));
                    const x = i * gap + (gap - barW) / 2;
                    const y = (h - barH) / 2;
                    const grad = ctx.createLinearGradient(0, y, 0, y + barH);
                    grad.addColorStop(0, '#22D3EE');
                    grad.addColorStop(0.35, '#818CF8');
                    grad.addColorStop(0.7, '#E879F9');
                    grad.addColorStop(1, '#FB7185');
                    ctx.save();
                    ctx.fillStyle = grad;
                    ctx.shadowColor = i % 2 === 0 ? '#22D3EE' : '#EC4899';
                    ctx.shadowBlur = isRunning ? 10 : 2;
                    ctx.beginPath();
                    ctx.roundRect(x, y, barW, barH, barW / 2);
                    ctx.fill();
                    ctx.restore();
                }
            }
            animId = requestAnimationFrame(draw);
        };
        animId = requestAnimationFrame(draw);

        return () => {
            active = false;
            if (animId) cancelAnimationFrame(animId);
            if (micStream) micStream.getTracks().forEach((t) => t.stop());
            if (audioCtx) audioCtx.close().catch(() => {});
        };
    }, [hasVoice, activeTasks, isRunning]);

    return (
        <div style={{ display: 'flex', flexDirection: 'column', height: '100%', padding: '12px', gap: '10px', background: '#0F172A', color: '#F8FAFC', overflowY: 'auto' }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '8px' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontWeight: 700, fontSize: '0.88rem' }}>
                    <Sparkles size={16} color="#F472B6" />
                    <span>AI &amp; ML Live Studio</span>
                </div>
                {hasVision && (
                    <button
                        onClick={() => setFacingMode((m) => (m === 'user' ? 'environment' : 'user'))}
                        title="Flip Camera"
                        style={{ background: '#1E293B', color: '#E2E8F0', border: '1px solid #334155', borderRadius: '6px', padding: '4px 8px', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '4px', fontSize: '0.75rem' }}
                    >
                        <RefreshCw size={12} /> Flip
                    </button>
                )}
            </div>

            {/* Camera View: Shown ONLY when vision/camera blocks are used */}
            {hasVision && (
                <div style={{ position: 'relative', width: '100%', aspectRatio: '4 / 3', borderRadius: '10px', overflow: 'hidden', background: '#020617', border: '1px solid #334155' }}>
                    <video
                        ref={videoRef}
                        playsInline
                        muted
                        style={{ width: '100%', height: '100%', objectFit: 'cover', transform: facingMode === 'user' ? 'scaleX(-1)' : 'none' }}
                    />
                    <canvas
                        ref={canvasRef}
                        width={320}
                        height={240}
                        style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', transform: facingMode === 'user' ? 'scaleX(-1)' : 'none', pointerEvents: 'none' }}
                    />
                    <div style={{ position: 'absolute', left: '8px', bottom: '8px', background: 'rgba(15,23,42,0.78)', padding: '3px 8px', borderRadius: '6px', fontSize: '0.72rem', color: '#38BDF8', display: 'flex', alignItems: 'center', gap: '5px' }}>
                        <Camera size={12} /> {status}
                    </div>
                </div>
            )}

            {/* Apple-Style Vibrant Voice Decibel Graph + Spoken Words: Shown ONLY when voice blocks are used */}
            {hasVoice && (
                <div style={{
                    background: 'radial-gradient(circle at 50% 35%, rgba(168, 85, 247, 0.25), rgba(15, 23, 42, 0.96) 72%)',
                    border: isRunning ? '1px solid rgba(232, 121, 249, 0.55)' : '1px solid #312E81',
                    boxShadow: isRunning ? '0 0 24px rgba(168, 85, 247, 0.28), inset 0 0 18px rgba(34, 211, 238, 0.12)' : 'none',
                    borderRadius: '14px',
                    padding: '12px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '8px',
                    alignItems: 'center',
                    transition: 'box-shadow 0.25s ease, border-color 0.25s ease',
                }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', fontSize: '0.75rem', color: '#E9D5FF', fontWeight: 700, letterSpacing: '0.02em' }}>
                        <Mic size={13} color={isRunning ? '#22D3EE' : '#A855F7'} />
                        <span>{isRunning ? 'Listening / Speaking' : 'Voice Ready'}</span>
                    </div>
                    <canvas ref={voiceCanvasRef} width={560} height={176} style={{ width: '100%', height: '88px' }} />
                    <div style={{ width: '100%', textAlign: 'center', fontSize: '0.84rem', fontWeight: 600, color: '#F8FAFC', minHeight: '24px', padding: '5px 10px', background: 'rgba(15,23,42,0.72)', border: '1px solid rgba(148, 163, 184, 0.18)', borderRadius: '8px' }}>
                        {snapshot.voiceCommand || snapshot.lastSpokenText || 'Say something...'}
                    </div>
                </div>
            )}

            {/* Minimal AI Running Animation: Shown when NO camera and NO voice blocks are used */}
            {!hasVision && !hasVoice && (
                <div style={{ background: 'linear-gradient(145deg, #1E293B, #0F172A)', border: '1px solid #334155', borderRadius: '12px', padding: '28px 16px', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: '12px' }}>
                    <div style={{ width: '64px', height: '64px', borderRadius: '999px', background: isRunning ? 'linear-gradient(135deg, #EC4899, #7C3AED)' : '#1E293B', display: 'flex', alignItems: 'center', justifyContent: 'center', boxShadow: isRunning ? '0 0 28px rgba(168, 85, 247, 0.55)' : 'none', transition: 'all 0.3s ease' }}>
                        <Cpu size={28} color={isRunning ? '#FFFFFF' : '#64748B'} />
                    </div>
                    <div style={{ fontSize: '0.95rem', fontWeight: 700, color: isRunning ? '#F8FAFC' : '#94A3B8' }}>
                        {isRunning ? 'AI Live Mode Running...' : 'AI Live Mode Ready'}
                    </div>
                    <div style={{ fontSize: '0.75rem', color: '#94A3B8', textAlign: 'center' }}>
                        Streaming commands directly to TEN DevKit
                    </div>
                </div>
            )}

            <div style={{ display: 'flex', gap: '8px' }}>
                {!isRunning ? (
                    <button onClick={onRunAI} style={{ flex: 1, background: '#10B981', color: '#fff', border: 'none', borderRadius: '8px', padding: '8px', fontWeight: 700, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}>
                        <Play size={14} fill="#fff" /> Run AI Blocks
                    </button>
                ) : (
                    <button onClick={onStopAI} style={{ flex: 1, background: '#EF4444', color: '#fff', border: 'none', borderRadius: '8px', padding: '8px', fontWeight: 700, cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '6px' }}>
                        <Square size={14} fill="#fff" /> Stop AI Mode
                    </button>
                )}
            </div>

            {hasVision && (
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px', fontSize: '0.75rem' }}>
                    {activeTasks.includes('face') && (
                        <>
                            <div style={{ background: '#1E293B', padding: '6px 8px', borderRadius: '6px' }}>Face: <b>{snapshot.faceEmotion}</b> ({snapshot.faceCount})</div>
                            <div style={{ background: '#1E293B', padding: '6px 8px', borderRadius: '6px' }}>Eye: <b>{snapshot.eyeState}</b></div>
                        </>
                    )}
                    {activeTasks.includes('hand') && (
                        <div style={{ gridColumn: '1 / -1', background: '#1E293B', padding: '6px 8px', borderRadius: '6px' }}>Fingers: <b>{snapshot.fingerCount}</b> ({snapshot.handGesture} · {snapshot.palmSide})</div>
                    )}
                    {activeTasks.includes('color') && (
                        <div style={{ background: '#1E293B', padding: '6px 8px', borderRadius: '6px' }}>Colour: <b>{snapshot.colorName}</b></div>
                    )}
                    {activeTasks.includes('object') && (
                        <div style={{ background: '#1E293B', padding: '6px 8px', borderRadius: '6px' }}>Object: <b>{snapshot.objectLabel}</b></div>
                    )}
                    {activeTasks.includes('qr') && (
                        <div style={{ gridColumn: '1 / -1', background: '#1E293B', padding: '6px 8px', borderRadius: '6px' }}>QR: <b>{snapshot.qrText || '—'}</b></div>
                    )}
                    {activeTasks.includes('ocr') && (
                        <div style={{ gridColumn: '1 / -1', background: '#1E293B', padding: '6px 8px', borderRadius: '6px' }}>OCR: <b>{snapshot.ocrText || '—'}</b></div>
                    )}
                </div>
            )}
        </div>
    );
};

export default AIMLStudioPanel;
