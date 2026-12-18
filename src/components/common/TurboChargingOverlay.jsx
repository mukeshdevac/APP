import React, { useEffect, useRef, useState } from 'react';
import { motion as Motion, AnimatePresence } from 'framer-motion';
import { Zap } from 'lucide-react';

/**
 * Displays a 2-second Turbo Charging animation overlay when charger connection is detected.
 */
const TurboChargingOverlay = ({ isConnected, telemetry }) => {
    const [visible, setVisible] = useState(false);
    const prevChargingRef = useRef(false);
    const timerRef = useRef(null);

    const isCharging = Boolean(isConnected && telemetry?.chg);
    const pct = telemetry?.pct !== undefined ? telemetry.pct : (telemetry?.b ?? 0);
    const volts = Number(telemetry?.v || 0);

    useEffect(() => {
        if (!isConnected) {
            prevChargingRef.current = false;
            setVisible(false);
            if (timerRef.current) {
                clearTimeout(timerRef.current);
                timerRef.current = null;
            }
            return;
        }

        if (isCharging && !prevChargingRef.current) {
            setVisible(true);
            if (timerRef.current) clearTimeout(timerRef.current);
            timerRef.current = setTimeout(() => {
                setVisible(false);
                timerRef.current = null;
            }, 2000);
        }
        prevChargingRef.current = isCharging;
    }, [isConnected, isCharging]);

    useEffect(() => () => {
        if (timerRef.current) clearTimeout(timerRef.current);
    }, []);

    return (
        <AnimatePresence>
            {visible && (
                <Motion.div
                    key="turbo-charging-overlay"
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    exit={{ opacity: 0 }}
                    transition={{ duration: 0.22 }}
                    style={{
                        position: 'fixed',
                        inset: 0,
                        zIndex: 9999,
                        pointerEvents: 'none',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        background: 'radial-gradient(circle at center, rgba(6, 182, 212, 0.16), rgba(2, 6, 23, 0.55) 65%)',
                    }}
                >
                    <Motion.div
                        initial={{ scale: 0.78, opacity: 0 }}
                        animate={{ scale: 1, opacity: 1 }}
                        exit={{ scale: 0.88, opacity: 0 }}
                        transition={{ duration: 0.26, ease: 'easeOut' }}
                        style={{
                            position: 'relative',
                            width: '210px',
                            height: '210px',
                            borderRadius: '999px',
                            background: 'radial-gradient(circle at 50% 40%, #0F172A, #020617)',
                            border: '1px solid rgba(34, 211, 238, 0.45)',
                            boxShadow: '0 0 48px rgba(6, 182, 212, 0.45), inset 0 0 28px rgba(16, 185, 129, 0.2)',
                            display: 'flex',
                            flexDirection: 'column',
                            alignItems: 'center',
                            justifyContent: 'center',
                            gap: '4px',
                        }}
                    >
                        {/* Outer Spinning Turbo Energy Ring */}
                        <Motion.div
                            animate={{ rotate: 360 }}
                            transition={{ repeat: Infinity, duration: 1.1, ease: 'linear' }}
                            style={{
                                position: 'absolute',
                                inset: '-6px',
                                borderRadius: '999px',
                                border: '3px solid transparent',
                                borderTopColor: '#22D3EE',
                                borderRightColor: '#10B981',
                                filter: 'drop-shadow(0 0 10px rgba(34, 211, 238, 0.85))',
                            }}
                        />

                        {/* Inner Counter-Spinning Ring */}
                        <Motion.div
                            animate={{ rotate: -360 }}
                            transition={{ repeat: Infinity, duration: 1.6, ease: 'linear' }}
                            style={{
                                position: 'absolute',
                                inset: '8px',
                                borderRadius: '999px',
                                border: '2px solid transparent',
                                borderBottomColor: '#38BDF8',
                                borderLeftColor: '#34D399',
                                opacity: 0.75,
                            }}
                        />

                        <Motion.div
                            animate={{ scale: [1, 1.18, 1] }}
                            transition={{ repeat: Infinity, duration: 0.7, ease: 'easeInOut' }}
                        >
                            <Zap size={32} color="#22D3EE" fill="#22D3EE" />
                        </Motion.div>

                        <div style={{ fontSize: '2rem', fontWeight: 900, color: '#F8FAFC', lineHeight: 1, letterSpacing: '-0.02em' }}>
                            {pct}%
                        </div>
                        <div style={{ fontSize: '0.72rem', fontWeight: 800, color: '#34D399', letterSpacing: '0.14em', textTransform: 'uppercase' }}>
                            TURBO CHARGING
                        </div>
                        {volts > 0 && (
                            <div style={{ fontSize: '0.7rem', fontWeight: 600, color: '#94A3B8' }}>
                                {volts.toFixed(2)}V
                            </div>
                        )}
                    </Motion.div>
                </Motion.div>
            )}
        </AnimatePresence>
    );
};

export default TurboChargingOverlay;
