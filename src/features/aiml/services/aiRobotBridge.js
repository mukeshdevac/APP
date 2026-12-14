import { connectionManager } from '../../../utils/ConnectionManager';

class AIRobotBridge {
    constructor() {
        this._running = false;
        this._heartbeat = null;
        this._cache = {};
        this._pending = null;
        connectionManager.onAiResponse = (line) => this._handleIncoming(line);
    }

    _handleIncoming(line) {
        if (this._pending && line.startsWith(this._pending.prefix)) {
            const { resolve, timer } = this._pending;
            clearTimeout(timer);
            this._pending = null;
            resolve(line);
        }
    }

    isRunning() {
        return this._running;
    }

    async startSession() {
        this._running = true;
        this._cache = {};
        if (connectionManager.isConnected) {
            await connectionManager.write('AI_MODE:ON\n');
        }
        if (this._heartbeat) clearInterval(this._heartbeat);
        this._heartbeat = setInterval(() => {
            if (this._running && connectionManager.isConnected) {
                connectionManager.write('AI:PING\n').catch(() => {});
            }
        }, 350);
    }

    async stopSession() {
        this._running = false;
        if (this._heartbeat) {
            clearInterval(this._heartbeat);
            this._heartbeat = null;
        }
        this._cache = {};
        if (connectionManager.isConnected) {
            await connectionManager.write('AI:STOP\n').catch(() => {});
            await connectionManager.write('AI_MODE:OFF\n').catch(() => {});
        }
    }

    async _sendIfChanged(key, cmd) {
        if (!this._running || !connectionManager.isConnected) return;
        if (this._cache[key] === cmd) return;
        this._cache[key] = cmd;
        await connectionManager.write(cmd + '\n');
    }

    async _query(cmd, prefix, timeoutMs = 250) {
        if (!this._running || !connectionManager.isConnected) return null;
        if (this._pending) {
            clearTimeout(this._pending.timer);
            this._pending.resolve(null);
            this._pending = null;
        }
        return new Promise((resolve) => {
            const timer = setTimeout(() => {
                this._pending = null;
                resolve(null);
            }, timeoutMs);
            this._pending = { prefix, resolve, timer };
            connectionManager.write(cmd + '\n').catch(() => {
                clearTimeout(timer);
                this._pending = null;
                resolve(null);
            });
        });
    }

    async motor(id, speed) {
        const s = Math.max(-100, Math.min(100, Math.round(Number(speed) || 0)));
        await this._sendIfChanged(`m_${id}`, `AI:M:${id}:${s}`);
    }

    async dualMotor(left, right) {
        const l = Math.max(-100, Math.min(100, Math.round(Number(left) || 0)));
        const r = Math.max(-100, Math.min(100, Math.round(Number(right) || 0)));
        if (this._cache.dual === `${l},${r}`) return;
        this._cache.dual = `${l},${r}`;
        this._cache.m_1 = `AI:M:1:${l}`;
        this._cache.m_2 = `AI:M:2:${r}`;
        if (this._running && connectionManager.isConnected) {
            await connectionManager.write(`AI:DUAL:${l}:${r}\n`);
        }
    }

    async stopMotors() {
        this._cache.m_1 = null;
        this._cache.m_2 = null;
        this._cache.m_3 = null;
        this._cache.dual = null;
        if (this._running && connectionManager.isConnected) {
            await connectionManager.write('AI:STOP\n');
        }
    }

    async output(id, speed) {
        const s = Math.max(0, Math.min(100, Math.round(Number(speed) || 0)));
        await this._sendIfChanged(`out_${id}`, `AI:OUT:${id}:${s}`);
    }

    async servo(id, deg) {
        const d = Math.max(0, Math.min(180, Math.round(Number(deg) || 90)));
        await this._sendIfChanged(`s_${id}`, `AI:S:${id}:${d}`);
    }

    async rgb(r, g, b) {
        const rr = Math.max(0, Math.min(255, Math.round(Number(r) || 0)));
        const gg = Math.max(0, Math.min(255, Math.round(Number(g) || 0)));
        const bb = Math.max(0, Math.min(255, Math.round(Number(b) || 0)));
        await this._sendIfChanged('rgb', `AI:RGB:${rr},${gg},${bb}`);
    }

    async rgbOff() {
        await this.rgb(0, 0, 0);
    }

    async buzz(freq, ms) {
        if (!this._running || !connectionManager.isConnected) return;
        await connectionManager.write(`AI:BUZZ:${Math.round(freq)},${Math.round(ms)}\n`);
    }

    async oledPrint(line, text) {
        const clean = String(text ?? '').replace(/[\r\n:]/g, ' ').slice(0, 16);
        await this._sendIfChanged(`oled_${line}`, `AI:OLED:${line}:${clean}`);
    }

    async oledClear() {
        Object.keys(this._cache).forEach((k) => {
            if (k.startsWith('oled_')) delete this._cache[k];
        });
        if (this._running && connectionManager.isConnected) {
            await connectionManager.write('AI:CLEAR\n');
        }
    }

    async digitalWrite(pin, state) {
        await this._sendIfChanged(`dw_${pin}`, `AI:DW:${pin}:${state ? 1 : 0}`);
    }

    async digitalRead(pin) {
        const res = await this._query(`AI:DR:${pin}`, `AI_RES:DR:${pin}:`);
        return res ? Number(res.split(':')[3] || 0) : 0;
    }

    async analogRead(pin) {
        const res = await this._query(`AI:AR:${pin}`, `AI_RES:AR:${pin}:`);
        return res ? Number(res.split(':')[3] || 0) : 0;
    }

    async sensorRead(port) {
        const res = await this._query(`AI:SN:${port}`, `AI_RES:SN:${port}:`);
        return res ? Number(res.split(':')[3] || 0) : 0;
    }

    async ultrasonicRead(trig = 17, echo = 16) {
        const res = await this._query(`AI:US:${trig}:${echo}`, 'AI_RES:US:', 350);
        return res ? Number(res.split(':')[2] || 999) : 999;
    }

    async i2cRead(addr, reg, nbytes = 1) {
        const res = await this._query(`AI:I2C_R:${addr}:${reg}:${nbytes}`, 'AI_RES:I2C:');
        return res ? Number(res.split(':')[2] || 0) : 0;
    }

    async i2cWrite(addr, reg, val) {
        if (this._running && connectionManager.isConnected) {
            await connectionManager.write(`AI:I2C_W:${addr}:${reg}:${val}\n`);
        }
    }
}

export const aiRobotBridge = new AIRobotBridge();
