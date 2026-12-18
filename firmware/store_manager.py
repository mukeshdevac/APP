
"""
TEN Robotics - Store Manager & System Lifecycle for ESP32 DevKit V1 (PCB V2)
Integrates Original Logo Boot Screen, 7-Page Multi-Screen UI, Always-On BLE with NUS & LOF,
Interactive Motor Tester, Live Sensor HUD, Closed-Loop Upload Engine, and Battery Telemetry.
Website: https://www.tenrobotics.in/
"""

import io
import select
import sys
import uos
import machine
import time
import os
import gc
import micropython
import hardware
from buzzer import buzzer

micropython.alloc_emergency_exception_buf(100)

_MOTOR_PIN_MAP = [
    (hardware.M1_IN1, hardware.M1_IN2), # 0: M1 (Left)
    (hardware.M2_IN1, hardware.M2_IN2), # 1: M2 (Right)
    (hardware.M3_IN1, hardware.M3_IN2), # 2: M3 (Aux 1)
    (hardware.M4_IN1, hardware.M4_IN2), # 3: M4 (Aux 2)
]




class StoreManager:
    def __init__(self):
        self.header_text          = "TEN ROBOTICS ESP32 V1"
        self.bt_status            = "DISC"
        self.prog_status          = "STOPPED" # STOPPED, RUNNING
        self.last_error           = None
        self._in_exec             = False
        self.pending_start        = False
        self.exec_start_ticks     = 0
        self.is_uploading         = False
        self.last_power_telemetry = 0
        self.serial_active        = True

        # Multi-Page Display State (9 Pages Total: 0..8)
        self.total_pages          = 9
        self.current_page         = 0
        self.last_ui_refresh      = 0
        self.last_volts           = 0.0
        self.last_pct             = 0
        self.last_ma              = 0.0
        self._smooth_volts        = None
        self._smooth_ma           = None
        self._batt_initialized    = False
        self.is_charging          = False
        self.is_full_charged      = False
        self._chg_prev_volts      = None
        self._chg_peak_volts      = 0.0
        self._chg_rise_count      = 0
        self._chg_fall_count      = 0
        self._chg_anim_start      = 0
        self._chg_anim_until      = 0
        self._hw_active_until     = 0
        self.dev_name             = "TEN_DEVKIT"

        # Active Python File Name
        self.active_filename      = "app.py"

        # Screensaver Config (Page 8)
        self.screensaver_enabled        = True
        self.screensaver_timeout_options = [15000, 30000, 60000, 120000, 300000]
        self.screensaver_timeout_labels  = ["15 SEC", "30 SEC", "1 MIN", "2 MIN", "5 MIN"]
        self.screensaver_timeout_idx    = 1 # 30 SEC default
        self.saver_cursor               = 0 # 0: MODE, 1: TIME
        self._load_settings()

        # Protocol Buffers & Upload State
        self._serial_buf          = bytearray()
        self._ble_buf             = bytearray()
        self._wifi_buf            = bytearray()
        self._upload_file         = None
        self._upload_total_lines  = 0
        self._upload_current_line = 0
        self._upload_target_file  = "app.py"
        self._last_upload_ui_update = 0

        # Feature 1: Low Battery Alarm Configuration
        self.low_batt_alarm_enabled = True
        self.last_low_batt_beep     = 0

        # Feature 2: Interactive Motor Test
        self.motor_cursor           = 0  # 0: Motor Select (MTR), 1: Speed Select (SPD), 2: PWM Freq (FRQ)
        self.motor_test_idx         = 0  # 0: M1, 1: M2, 2: M3, 3: OUT
        self.motor_test_speeds      = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100, -10, -20, -30, -40, -50, -60, -70, -80, -90, -100]
        self.motor_test_spd_idx     = 5  # Default +60%
        self.motor_test_freqs       = [500, 1000, 2000, 5000, 10000, 15000, 20000, 25000, 30000]
        self.motor_test_freq_idx    = 6  # Default 20000 Hz (20kHz)
        self.motor_test_running     = False
        self.motor_test_start_ticks = 0
        self._active_motor_pwms     = []

        # Feature 3: Interactive Servo Test & Sweep (Page 4, S1=GPIO 18, S2=GPIO 19)
        self.servo_cursor            = 0  # 0: SRV (S1/S2), 1: FROM, 2: TO
        self.servo_idx               = 0  # 0: S1 (D18), 1: S2 (D19)
        self.servo_from              = 0
        self.servo_to                = 180
        self.servo_curr_angle        = 0.0
        self.servo_sweep_dir         = 1
        self.servo_sweep_running     = False
        self.servo_sweep_start_ticks = 0
        self._active_servo_pwm       = None
        self._active_servo_pin       = None

        # Feature 5: AI & ML Slave Listener Mode (Page 8 -> 9/9: AI MODE)
        self.ai_mode                 = False
        self.ai_last_cmd             = "STANDBY"
        self.ai_last_cmd_ticks       = 0
        self.ai_wd_tripped           = False
        self._ai_motor_pwms          = {}
        self._ai_servo_pwms          = {}
        self._ai_oled_override       = False
        self._pending_notify         = None
        self._serial_connected       = False

        # Feature 4: Live Sensor Test / HUD
        self.sensor_view_idx        = 0  # 0: ALL (S1..S3), 1: S1, 2: S2, 3: S3
        self.sensor_paused          = False

        # Physical Pushbutton State Machine (VP/GPIO36 & VN/GPIO39, external 3.3V pull-ups)
        self.btn_screen = machine.Pin(hardware.BTN2, machine.Pin.IN)
        self.btn_start  = machine.Pin(hardware.BTN1, machine.Pin.IN)
        
        self.btn1_down              = False
        self.btn1_press_tick        = 0
        self.btn1_long_triggered    = False

        self.btn2_down              = False
        self.btn2_press_tick        = 0
        self.btn2_long_triggered    = False

        # I2C Bus & Display Initialization
        print("MGR: Initializing I2C Bus (SDA=21, SCL=22)...")
        self.i2c = None
        self.display = None
        self.ina219 = None

        try:
            self.i2c = machine.I2C(0, sda=machine.Pin(hardware.I2C_SDA), scl=machine.Pin(hardware.I2C_SCL), freq=400000)
            devices = self.i2c.scan()
            print("MGR: I2C Devices Found:", [hex(d) for d in devices])

            # INA219 Digital Power Monitor (0x40)
            if 0x40 in devices:
                try:
                    import ina219
                    self.ina219 = ina219.INA219(self.i2c, addr=0x40)
                    print("MGR: INA219 Power Monitor Initialized.")
                except Exception as e:
                    print("MGR: INA219 Init Warning:", e)

            # 1.3" OLED Display (SH1106 with SSD1306 fallback at 0x3C or 0x3D)
            oled_addr = next((d for d in [0x3C, 0x3D] if d in devices), None)
            if oled_addr:
                try:
                    import sh1106
                    self.display = sh1106.SH1106_I2C(128, 64, self.i2c, addr=oled_addr)
                    print(f"MGR: OLED 1.3\" Display (SH1106) Initialized at {hex(oled_addr)}.")
                except Exception as e:
                    try:
                        import ssd1306
                        self.display = ssd1306.SSD1306_I2C(128, 64, self.i2c, addr=oled_addr)
                        print(f"MGR: OLED Display (SSD1306) Initialized at {hex(oled_addr)}.")
                    except Exception as e2:
                        print("MGR: Display Init Error:", e2)
            else:
                print("MGR: OLED Display not found on I2C bus.")

        except Exception as e:
            print("MGR: I2C Init Error:", e)

        # Screensaver & Idle Timer (30 seconds)
        self.is_screensaver         = False
        self.last_activity_ticks    = time.ticks_ms()
        self.screensaver            = None
        try:
            import screensaver
            self.screensaver = screensaver.Screensaver(self.display)
            print("MGR: Screensaver Animation Engine Loaded.")
        except Exception as e:
            print("MGR: Screensaver Init Warning:", e)

        # Cyber Dinosaur Mascot Runner Mini-Game (7th Screen)
        self.runner_game = None
        try:
            import runner_game
            self.runner_game = runner_game.CyberRunnerGame(self.display)
            print("MGR: Cyber Runner Mini-Game Loaded.")
        except Exception as e:
            print("MGR: Runner Game Init Warning:", e)

        # Analog Sensor ADC Initializations (SN1, SN2, SN3)
        self.adc_s1 = None
        self.adc_s2 = None
        self.adc_s3 = None
        try:
            self.adc_s1 = machine.ADC(machine.Pin(hardware.SN1))
            self.adc_s1.atten(machine.ADC.ATTN_11DB)
            self.adc_s2 = machine.ADC(machine.Pin(hardware.SN2))
            self.adc_s2.atten(machine.ADC.ATTN_11DB)
            self.adc_s3 = machine.ADC(machine.Pin(hardware.SN3))
            self.adc_s3.atten(machine.ADC.ATTN_11DB)
        except Exception as e:
            print("MGR: Sensor ADC Init Warning:", e)

        # Show Original High-Fidelity TEN Robotics Splash Screen
        self.draw_logo()

        # Startup Chime Audio
        try:
            buzzer.play_startup()
        except Exception as e:
            print("Audio Init Warning:", e)

        # Hold boot logo for 1.2s for clean startup experience
        time.sleep_ms(1200)

        # Initialize Always-On Bluetooth (BLE) Manager
        self.ble_mgr = None
        try:
            import ble_manager
            self.ble_mgr = ble_manager.BLEManager(self)
            self.dev_name = self.ble_mgr.device_name
            self.bt_status = "ADV"
            print(f"MGR: Always-On Bluetooth Active ({self.dev_name}).")
        except Exception as e:
            print("MGR: BLE Init Warning:", e)

        # Initialize WiFi & WebSocket Server Engine
        self.wifi_mgr = None
        try:
            import wifi_manager
            self.wifi_mgr = wifi_manager.WiFiManager(self)
            print(f"MGR: WiFi WebSocket Server Active ({self.wifi_mgr.ip_address}:8266).")
        except Exception as e:
            print("MGR: WiFi Init Warning:", e)

        # Serial Poller
        self._poller = select.poll()
        self._poller.register(sys.stdin, select.POLLIN)

        # Transition to initial interactive UI page
        self.render_active_page()

    def _load_settings(self):
        """Load persistent device settings from flash filesystem."""
        try:
            import ujson
            with open("sys_cfg.json", "r") as f:
                data = ujson.loads(f.read())
                self.screensaver_enabled = data.get("saver_on", True)
                self.screensaver_timeout_idx = data.get("saver_time", 1)
                self.active_filename = data.get("active_file", "app.py")
        except Exception:
            self.screensaver_enabled = True
            self.screensaver_timeout_idx = 1
            self.active_filename = "app.py"

    def _save_settings(self):
        """Save device settings persistently to flash filesystem."""
        try:
            import ujson
            data = {
                "saver_on": self.screensaver_enabled,
                "saver_time": self.screensaver_timeout_idx,
                "active_file": getattr(self, 'active_filename', 'app.py')
            }
            with open("sys_cfg.json", "w") as f:
                f.write(ujson.dumps(data))
        except Exception:
            pass

    def draw_logo(self):
        """Render the official high-fidelity TEN Robotics logo splash screen."""
        if not self.display:
            return
        try:
            from logo import TEN_LOGO
            if hasattr(self.display, 'buffer'):
                self.display.buffer[:] = TEN_LOGO
            self.display.show()
        except Exception as e:
            try:
                self.display.fill(0)
                self.display.rect(2, 2, 124, 60, 1)
                self.display.text("TEN ROBOTICS", 16, 20, 1)
                self.display.text("ESP32 READY", 20, 38, 1)
                self.display.show()
            except Exception:
                pass

    # ─────────────────────────────────────────────────────────────────────────────
    # Page Renderers
    # ─────────────────────────────────────────────────────────────────────────────

    def render_page_connection(self):
        """Page 0 (1/8: HOME): Friendly Bluetooth Icon with Animation & Device Name."""
        d = self.display
        if not d: return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("1/9: BLUETOOTH", 8, 2, 0)

        # Centered Bluetooth Icon (x=64, y=15..41)
        cx, cy = 64, 28
        is_conn = (self.bt_status == "CONN")

        # Draw classic Bluetooth rune (bold 2px stem + triangles)
        d.line(cx, cy - 11, cx, cy + 11, 1)
        d.line(cx + 1, cy - 11, cx + 1, cy + 11, 1)
        d.line(cx, cy - 11, cx + 7, cy - 5, 1)
        d.line(cx + 7, cy - 5, cx - 5, cy + 5, 1)
        d.line(cx, cy + 11, cx + 7, cy + 5, 1)
        d.line(cx + 7, cy + 5, cx - 5, cy - 5, 1)

        # Animated radiating signal bars (left & right of icon)
        phase = 2 if is_conn else ((time.ticks_ms() // 350) % 3)
        if phase >= 1:
            # Inner wave
            d.line(cx - 12, cy - 4, cx - 14, cy, 1)
            d.line(cx - 14, cy, cx - 12, cy + 4, 1)
            d.line(cx + 13, cy - 4, cx + 15, cy, 1)
            d.line(cx + 15, cy, cx + 13, cy + 4, 1)
        if phase >= 2:
            # Outer wave
            d.line(cx - 18, cy - 7, cx - 21, cy, 1)
            d.line(cx - 21, cy, cx - 18, cy + 7, 1)
            d.line(cx + 19, cy - 7, cx + 22, cy, 1)
            d.line(cx + 22, cy, cx + 19, cy + 7, 1)

        # Show Bluetooth Device Name below icon (centered)
        name = str(getattr(self, 'dev_name', 'TEN_DEVKIT'))[:16]
        nx = max(0, (128 - len(name) * 8) // 2)
        d.text(name, nx, 45, 1)

        # Simple non-technical status below name
        status_txt = "CONNECTED" if is_conn else "READY TO PAIR"
        sx = max(0, (128 - len(status_txt) * 8) // 2)
        d.text(status_txt, sx, 55, 1)
        d.show()

    def render_page_script(self):
        """Page 1 (2/8: PROGRAM): Existing Script & Execution Status."""
        d = self.display
        if not d: return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("2/9: PROGRAM", 16, 2, 0)

        fname = getattr(self, 'active_filename', 'app.py')
        d.text(f"FILE: {fname[:10]}", 6, 18, 1)
        try:
            fsize = os.stat(fname)[6]
            size_str = f"{fsize} B"
        except Exception:
            try:
                fsize = os.stat("app.py")[6]
                size_str = f"{fsize} B"
            except Exception:
                size_str = "NONE"
                fsize = 0
        d.text(f"SIZE: {size_str[:9]}", 6, 33, 1)

        if self.prog_status == "RUNNING":
            elapsed = (time.ticks_diff(time.ticks_ms(), self.exec_start_ticks)) // 1000
            d.text(f"RUN : {elapsed}s", 6, 48, 1)
        elif self.last_error == "NO CODE" or fsize <= 0:
            d.text("STAT: NO CODE", 6, 48, 1)
        elif self.last_error:
            err_s = str(self.last_error)[:9]
            d.text(f"ERR : {err_s}", 6, 48, 1)
        else:
            d.text("STAT: READY", 6, 48, 1)

        d.show()

    def render_page_power(self):
        """Page 2 (3/8: BATTERY - 2S Li-ion): Power, Gauge & Low-Battery Alarm Setting."""
        d = self.display
        if not d: return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("3/9: BATTERY 2S", 8, 2, 0)

        d.text(f"VOLT: {self.last_volts:.2f}V", 6, 15, 1)
        if self.is_charging:
            chg_lbl = "FULL" if self.is_full_charged else "CHARGING"
            if self.ina219:
                d.text(f"{chg_lbl} {int(self.last_ma)}mA", 6, 26, 1)
            else:
                d.text(f"STATE: {chg_lbl}", 6, 26, 1)
        elif self.ina219:
            d.text(f"CURR: {int(self.last_ma)} mA", 6, 26, 1)
        else:
            d.text("CURR: N/A", 6, 26, 1)

        d.text("LOW BATT:", 6, 38, 1)
        if self.low_batt_alarm_enabled:
            d.fill_rect(82, 36, 40, 11, 1)
            d.text(" ON ", 86, 38, 0)
        else:
            d.rect(82, 36, 40, 11, 1)
            d.text(" OFF", 84, 38, 1)

        # Graphic Battery Bar (animated pulse when actively charging)
        d.rect(6, 51, 74, 10, 1)
        d.rect(80, 53, 3, 6, 1)
        disp_pct = self.last_pct
        if self.is_charging and not self.is_full_charged:
            anim = ((time.ticks_ms() // 450) % 4) * 8
            disp_pct = min(100, self.last_pct + anim)
        fill_w = int((max(0, min(100, disp_pct)) / 100.0) * 70)
        if fill_w > 0:
            d.fill_rect(8, 53, fill_w, 6, 1)
        pct_s = f"{self.last_pct}%"
        d.text(pct_s, 88, 52, 1)
        d.show()

    def render_charging_anim(self):
        """3-second centered horizontal anime-style hyper-speed thunderbolt animation (flipped)."""
        d = self.display
        if not d: return
        now = time.ticks_ms()
        elapsed = max(0, time.ticks_diff(now, self._chg_anim_start))
        p = min(1.0, elapsed / 4000.0)
        # Slow-to-hyper-fast horizontal acceleration
        ease = p * p * (0.2 + 0.8 * p)
        tick = int(elapsed // (85 - int(ease * 60)))

        # Brief anime lightning-impact flash at hyper-speed peak
        flash = (0.78 <= p <= 0.85)
        bg = 1 if flash else 0
        fg = 0 if flash else 1
        d.fill(bg)

        bx, by = 64, 24

        # Horizontal hyper-speed anime transition streaks (right-to-left)
        num_lines = 5 + int(ease * 12)
        for i in range(num_lines):
            ly = 4 + ((i * 7 + tick * 2) % 43)
            llen = int(16 + ease * 58)
            lx = int(128 - ((tick * (9 + int(ease * 22)) + i * 31) % (128 + llen)))
            d.hline(max(0, lx), ly, min(llen, 128 - max(0, lx)), fg)

        # Horizontal energy beam sweep behind the centered bolt
        if ease > 0.15:
            beam_w = int(20 + ease * 108)
            d.hline(max(0, bx - beam_w // 2), by, min(128, beam_w), fg)

        # Centered Horizontal Thunderbolt (flipped: pointing right -> left)
        jx = ((tick % 3) - 1) if ease > 0.45 else 0
        jy = (((tick + 1) % 3) - 1) if ease > 0.65 else 0
        cx, cy = bx + jx, by + jy

        # Solid filled classic horizontal Thunderbolt (pointing right -> left)
        for dy in range(-11, 1):
            t = 11 + dy
            xl = cx + 2 - int(t * 0.55)
            xr = cx + 2 + int(t * 2.1)
            d.hline(xl, cy + dy, max(1, xr - xl), fg)
        for dy in range(0, 12):
            t = 11 - dy
            xl = cx - 2 - int(t * 2.1)
            xr = cx - 2 + int(t * 0.55)
            d.hline(xl, cy + dy, max(1, xr - xl), fg)

        # Horizontal electric spark arcs crackling off top & bottom
        if ease > 0.3:
            side = -1 if (tick % 2 == 0) else 1
            d.line(cx + 10, cy + side * 7, cx, cy + side * 14, fg)
            d.line(cx, cy + side * 14, cx - 12, cy + side * 9, fg)

        # Bottom charging HUD bar
        d.fill_rect(0, 51, 128, 13, fg)
        lbl = f"CHARGING {self.last_pct}%"
        lx = max(2, (128 - len(lbl) * 8) // 2)
        d.text(lbl, lx, 54, bg)
        d.show()

    def render_page_motor_test(self):
        """Page 3 (4/8: MOTOR TEST): Interactive Hardware Motor Tester."""
        d = self.display
        if not d: return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("4/9: MOTOR TEST", 8, 2, 0)

        mtr_names = ["M1-LEFT", "M2-RIGHT", "M3-AUX", "M4-AUX"]
        mtr_str = mtr_names[self.motor_test_idx]
        cur0 = "> " if self.motor_cursor == 0 else "  "
        d.text(f"{cur0}MTR:{mtr_str}", 4, 14, 1)

        spd_val = self.motor_test_speeds[self.motor_test_spd_idx]
        cur1 = "> " if self.motor_cursor == 1 else "  "
        dir_txt = "FWD" if spd_val > 0 else "REV"
        d.text(f"{cur1}SPD:{abs(spd_val):>3}% {dir_txt}", 4, 25, 1)

        freq_val = self.motor_test_freqs[self.motor_test_freq_idx]
        freq_str = f"{freq_val // 1000}kHz" if freq_val >= 1000 else f"{freq_val}Hz"
        cur2 = "> " if self.motor_cursor == 2 else "  "
        d.text(f"{cur2}FRQ:{freq_str}", 4, 36, 1)

        if self.motor_test_running:
            d.fill_rect(4, 49, 120, 13, 1)
            dots = "." * ((time.ticks_ms() // 250) % 4)
            d.text(f"> RUNNING{dots:<3} <", 8, 52, 0)
        else:
            d.rect(4, 49, 120, 13, 1)
            d.text("   STOPPED   ", 12, 52, 1)

        d.show()

    def render_page_servo_test(self):
        """Page 4 (5/8: SERVO TEST): Interactive Servo Sweep Tester (Pins S1=18, S2=19)."""
        d = self.display
        if not d: return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("5/9: SERVO TEST", 8, 2, 0)

        srv_name = "S1 (D18)" if self.servo_idx == 0 else "S2 (D19)"
        cur0 = "> " if self.servo_cursor == 0 else "  "
        d.text(f"{cur0}SRV:{srv_name}", 4, 15, 1)

        cur1 = "> " if self.servo_cursor == 1 else "  "
        d.text(f"{cur1}FROM: {self.servo_from:>3d} DEG", 4, 27, 1)

        cur2 = "> " if self.servo_cursor == 2 else "  "
        d.text(f"{cur2}TO  : {self.servo_to:>3d} DEG", 4, 39, 1)

        if self.servo_sweep_running:
            d.fill_rect(4, 51, 120, 12, 1)
            d.text(f"> SWEEP:{int(self.servo_curr_angle):>3d} <", 8, 53, 0)
        else:
            d.rect(4, 51, 120, 12, 1)
            d.text("   STOPPED   ", 12, 53, 1)

        d.show()

    def render_page_sensors(self):
        """Page 5 (6/8: SENSORS): Real-Time Live Analog Sensor Dashboard / HUD."""
        d = self.display
        if not d: return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("6/9: SENSORS", 16, 2, 0)

        if self.sensor_view_idx == 0:
            # Multi-Sensor Triple HUD (S1, S2, S3)
            readings = [
                ("S1", self.adc_s1.read() if self.adc_s1 else 0),
                ("S2", self.adc_s2.read() if self.adc_s2 else 0),
                ("S3", self.adc_s3.read() if self.adc_s3 else 0),
            ]
            y_offsets = [16, 30, 44]
            for i, (name, val) in enumerate(readings):
                y = y_offsets[i]
                d.text(name, 4, y, 1)
                d.rect(24, y, 54, 8, 1)
                bar_w = int((val / 4095.0) * 50)
                if bar_w > 0:
                    d.fill_rect(26, y + 2, bar_w, 4, 1)
                d.text(f"{val:>4}", 84, y, 1)
        else:
            # Single Sensor High-Precision Detail View
            s_num = self.sensor_view_idx
            adcs = [self.adc_s1, self.adc_s2, self.adc_s3]
            adc = adcs[s_num - 1]
            raw = adc.read() if adc else 0
            volts = round((raw / 4095.0) * 3.3, 2)
            pct = int((raw / 4095.0) * 100)

            d.text(f"PORT: SENSOR {s_num}", 6, 16, 1)
            d.text(f"RAW : {raw} / 4095", 6, 28, 1)
            d.text(f"VOLT: {volts:.2f} V", 6, 40, 1)

            # Horizontal Percentage Bar
            d.rect(6, 52, 72, 9, 1)
            bar_w = int((pct / 100.0) * 68)
            if bar_w > 0:
                d.fill_rect(8, 54, bar_w, 5, 1)
            d.text(f"{pct}%", 84, 53, 1)

        d.show()

    def render_page_screensaver(self):
        """Page 7 (8/8: SCREENSAVER): Screen Saver On/Off & Timer Configuration."""
        d = self.display
        if not d: return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("8/9: SCREENSAVER", 0, 2, 0)

        cur0 = "> " if self.saver_cursor == 0 else "  "
        d.text(f"{cur0}SAVER:", 4, 16, 1)
        if self.screensaver_enabled:
            d.fill_rect(76, 14, 46, 11, 1)
            d.text(" ON ", 84, 16, 0)
        else:
            d.rect(76, 14, 46, 11, 1)
            d.text(" OFF", 82, 16, 1)

        cur1 = "> " if self.saver_cursor == 1 else "  "
        time_label = self.screensaver_timeout_labels[self.screensaver_timeout_idx]
        d.text(f"{cur1}TIME :", 4, 30, 1)
        d.rect(74, 28, 50, 11, 1)
        d.text(time_label, 76, 30, 1)

        d.hline(0, 46, 128, 1)
        if self.saver_cursor == 0:
            d.text("BTN1: TOGGLE", 16, 50, 1)
        else:
            d.text("BTN1: SET TIMER", 4, 50, 1)
        d.show()

    def render_page_ai_mode(self):
        """Page 8 (9/9: AI MODE): Big Animated AI Logo with RUNNING / STOP Status."""
        d = self.display
        if not d or self._ai_oled_override:
            return
        d.fill(0)
        d.fill_rect(0, 0, 128, 11, 1)
        d.text("9/9: AI MODE", 16, 2, 0)

        # Big bold "AI" block letters (22px tall, centered x=40..88, y=17..39)
        # Letter 'A' (x=40..59, y=17..39)
        d.fill_rect(46, 17, 8, 4, 1)   # top bar
        d.fill_rect(41, 21, 5, 18, 1)  # left leg
        d.fill_rect(54, 21, 5, 18, 1)  # right leg
        d.fill_rect(46, 28, 8, 4, 1)   # cross bar

        # Letter 'I' (x=68..86, y=17..39)
        d.fill_rect(68, 17, 18, 4, 1)  # top serif
        d.fill_rect(74, 21, 6, 14, 1)  # stem
        d.fill_rect(68, 35, 18, 4, 1)  # bottom serif

        # Animated orbiting sparkles around "AI" when running
        if self.ai_mode:
            phase = (time.ticks_ms() // 250) % 4
            pts = ((24, 20), (100, 20), (100, 36), (24, 36))
            px, py = pts[phase]
            d.fill_rect(px - 2, py, 5, 1, 1)
            d.fill_rect(px, py - 2, 1, 5, 1)
            qx, qy = pts[(phase + 2) % 4]
            d.fill_rect(qx - 1, qy - 1, 3, 3, 1)

            d.fill_rect(12, 47, 104, 14, 1)
            if self.ai_wd_tripped:
                d.text("STOP (WD)", 28, 50, 0)
            else:
                dots = "." * ((time.ticks_ms() // 250) % 4)
                d.text(f"RUNNING{dots:<3}", 24, 50, 0)
        else:
            d.rect(12, 47, 104, 14, 1)
            d.text("STOP", 48, 50, 1)
        d.show()

    def show_running_screen(self):
        """Render official TEN Robotics Running Splash Screen when script executes."""
        if not self.display or self.is_uploading:
            return
        try:
            d = self.display
            d.fill(0)
            d.fill_rect(0, 0, 128, 12, 1)
            d.text("TEN ROBOTICS", 16, 2, 0)

            # Draw Running Mascot
            ox, oy = 6, 16
            d.pixel(ox + 3, oy, 1)
            d.pixel(ox + 4, oy + 1, 1)
            d.pixel(ox + 8, oy, 1)
            d.pixel(ox + 7, oy + 1, 1)
            d.fill_rect(ox + 2, oy + 2, 8, 5, 1)
            d.pixel(ox + 4, oy + 4, 0)
            d.pixel(ox + 7, oy + 4, 0)
            d.fill_rect(ox + 1, oy + 8, 10, 6, 1)
            d.pixel(ox + 4, oy + 10, 0)
            d.pixel(ox + 7, oy + 10, 0)
            d.fill_rect(ox + 2, oy + 15, 3, 5, 1)
            d.fill_rect(ox + 7, oy + 15, 3, 3, 1)

            # Center Text: max 12 chars wide from x=24
            d.text("RUNNING...", 24, 18, 1)
            fname = getattr(self, 'active_filename', 'app.py')
            if len(fname) > 12:
                disp_fname = fname[:11] + "~"
            else:
                disp_fname = fname
            d.text(f">{disp_fname}", 22, 30, 1)

            d.hline(0, 46, 128, 1)
            d.text("LIVE EXECUTION", 8, 50, 1)
            d.show()
        except Exception as e:
            print("MGR: Running screen render error:", e)

    def render_active_page(self):
        """Render the currently active interactive page."""
        if not self.display or self.is_uploading or self._in_exec:
            return
        try:
            if self.current_page == 0:
                self.render_page_connection()
            elif self.current_page == 1:
                self.render_page_script()
            elif self.current_page == 2:
                self.render_page_power()
            elif self.current_page == 3:
                self.render_page_motor_test()
            elif self.current_page == 4:
                self.render_page_servo_test()
            elif self.current_page == 5:
                self.render_page_sensors()
            elif self.current_page == 6:
                if self.runner_game:
                    self.runner_game.update()
            elif self.current_page == 7:
                self.render_page_screensaver()
            elif self.current_page == 8:
                self.render_page_ai_mode()
        except Exception as e:
            print("MGR: Render page error:", e)

    # ─────────────────────────────────────────────────────────────────────────────
    # Motor Test Driver Control
    # ─────────────────────────────────────────────────────────────────────────────

    def _apply_motor_test(self, idx, speed):
        self._stop_all_motors()
        if speed == 0:
            return
        pins = _MOTOR_PIN_MAP[idx]
        duty = int(abs(speed) / 100.0 * 1023)
        freq = self.motor_test_freqs[self.motor_test_freq_idx]
        try:
            p1 = machine.PWM(machine.Pin(pins[0]), freq=freq)
            p2 = machine.PWM(machine.Pin(pins[1]), freq=freq)
            if speed > 0:
                p1.duty(1023)
                p2.duty(1023 - duty)
            else:
                p1.duty(1023 - duty)
                p2.duty(1023)
            self._active_motor_pwms = [p1, p2]
        except Exception as e:
            print("MGR: Motor test drive error:", e)

    def _stop_all_motors(self):
        if hasattr(self, '_active_motor_pwms') and self._active_motor_pwms:
            for p in self._active_motor_pwms:
                try:
                    p.duty(0)
                    p.deinit()
                except Exception:
                    pass
            self._active_motor_pwms = []
        for pin_num in [hardware.M1_IN1, hardware.M1_IN2, hardware.M2_IN1, hardware.M2_IN2, hardware.M3_IN1, hardware.M3_IN2, hardware.M4_IN1, hardware.M4_IN2]:
            try:
                machine.Pin(pin_num, machine.Pin.OUT).value(0)
            except Exception:
                pass

    # ─────────────────────────────────────────────────────────────────────────────
    # Interactive Button Handlers & Screensaver Wakeup
    # ─────────────────────────────────────────────────────────────────────────────

    def record_activity(self):
        """Record user activity to prevent or wake from screensaver."""
        self.last_activity_ticks = time.ticks_ms()
        if self.is_screensaver:
            self.wake_from_screensaver()

    def wake_from_screensaver(self):
        """Instant wake-up from screensaver on any interaction."""
        self.is_screensaver = False
        self.last_activity_ticks = time.ticks_ms()
        self.btn1_down = False
        self.btn2_down = False
        self.btn1_long_triggered = True  # Consume click on release
        self.btn2_long_triggered = True  # Consume click on release
        buzzer.tone(1200, 30)
        self.render_active_page()

    def _set_servo_angle(self, pin_num, deg):
        """Set 50Hz PWM angle (0 to 180 deg) on specified servo pin."""
        deg = max(0, min(180, int(deg)))
        ns = int(1_000_000 + (deg / 180) * 1_000_000)
        try:
            if not hasattr(self, '_active_servo_pwm') or self._active_servo_pwm is None or self._active_servo_pin != pin_num:
                self._stop_servo()
                self._active_servo_pwm = machine.PWM(machine.Pin(pin_num), freq=50)
                self._active_servo_pin = pin_num
            try:
                self._active_servo_pwm.duty_ns(ns)
            except AttributeError:
                duty = int(1023 * ns / 20_000_000)
                self._active_servo_pwm.duty(duty)
        except Exception as e:
            print("MGR: Servo drive error:", e)

    def _stop_servo(self):
        """Safely release PWM resources on servo pin and detach GPIO matrix."""
        if hasattr(self, '_active_servo_pwm') and self._active_servo_pwm:
            pin = self._active_servo_pin
            try:
                self._active_servo_pwm.duty(0)
                self._active_servo_pwm.deinit()
            except Exception:
                pass
            if pin is not None:
                try:
                    # Reset GPIO matrix routing so LEDC channel reuse cannot drive the old pin
                    machine.Pin(pin, machine.Pin.OUT, value=0)
                except Exception:
                    pass
            self._active_servo_pwm = None
            self._active_servo_pin = None

    # ─────────────────────────────────────────────────────────────────────────────
    # AI & ML Slave Command Helpers
    # ─────────────────────────────────────────────────────────────────────────────

    def _stop_ai_outputs(self):
        """Stops all AI-mode motor, servo, and RGB outputs cleanly."""
        for key, pair in list(self._ai_motor_pwms.items()):
            for p in pair:
                try:
                    p.duty(0)
                    p.deinit()
                except Exception:
                    pass
        self._ai_motor_pwms = {}
        for pin_num, pwm in list(self._ai_servo_pwms.items()):
            try:
                pwm.duty(0)
                pwm.deinit()
                machine.Pin(pin_num, machine.Pin.OUT, value=0)
            except Exception:
                pass
        self._ai_servo_pwms = {}
        self._stop_all_motors()
        self._stop_servo()
        self._ai_oled_override = False
        try:
            import ten
            ten.rgb_off()
        except Exception:
            pass

    def _ai_set_motor(self, idx, speed):
        """Drive motor 1..4 independently in AI slave mode."""
        m_idx = max(0, min(len(_MOTOR_PIN_MAP) - 1, int(idx) - 1))
        pins = _MOTOR_PIN_MAP[m_idx]
        spd = max(-100, min(100, int(speed)))
        if m_idx not in self._ai_motor_pwms:
            self._ai_motor_pwms[m_idx] = (
                machine.PWM(machine.Pin(pins[0]), freq=20000),
                machine.PWM(machine.Pin(pins[1]), freq=20000),
            )
        p1, p2 = self._ai_motor_pwms[m_idx]
        duty = int(abs(spd) / 100.0 * 1023)
        if spd > 0:
            p1.duty(1023)
            p2.duty(1023 - duty)
        elif spd < 0:
            p1.duty(1023 - duty)
            p2.duty(1023)
        else:
            p1.duty(0)
            p2.duty(0)

    def _ai_set_servo(self, idx, deg):
        """Drive servo 1 (D18) or 2 (D19) independently in AI slave mode."""
        pin_num = hardware.S1 if int(idx) == 1 else hardware.S2
        deg = max(0, min(180, int(deg)))
        ns = int(1_000_000 + (deg / 180) * 1_000_000)
        if pin_num not in self._ai_servo_pwms:
            self._ai_servo_pwms[pin_num] = machine.PWM(machine.Pin(pin_num), freq=50)
        pwm = self._ai_servo_pwms[pin_num]
        try:
            pwm.duty_ns(ns)
        except AttributeError:
            pwm.duty(int(1023 * ns / 20_000_000))

    def _handle_ai_command(self, cmd):
        """Process live browser AI/ML slave commands."""
        self.ai_last_cmd_ticks = time.ticks_ms()
        self.ai_wd_tripped = False
        try:
            if cmd == "AI:PING":
                return
            elif cmd == "AI:STOP":
                self._stop_ai_outputs()
                self.ai_last_cmd = "STOP"
            elif cmd.startswith("AI:M:"):
                parts = cmd.split(":")
                self._ai_set_motor(int(parts[2]), int(parts[3]))
                self.ai_last_cmd = f"M{parts[2]}:{parts[3]}"
            elif cmd.startswith("AI:DUAL:"):
                parts = cmd.split(":")
                self._ai_set_motor(1, int(parts[2]))
                self._ai_set_motor(2, int(parts[3]))
                self.ai_last_cmd = f"DRIVE {parts[2]},{parts[3]}"
            elif cmd.startswith("AI:OUT:"):
                parts = cmd.split(":")
                pin_num = hardware.M4_IN1 if int(parts[2]) == 1 else hardware.M4_IN2
                spd = max(0, min(100, int(parts[3])))
                pwm = self._ai_servo_pwms.get(pin_num)
                if pwm is None:
                    pwm = machine.PWM(machine.Pin(pin_num), freq=20000)
                    self._ai_servo_pwms[pin_num] = pwm
                pwm.duty(int(spd / 100.0 * 1023))
                self.ai_last_cmd = f"OUT{parts[2]}:{spd}%"
            elif cmd.startswith("AI:S:"):
                parts = cmd.split(":")
                self._ai_set_servo(int(parts[2]), int(parts[3]))
                self.ai_last_cmd = f"S{parts[2]}:{parts[3]}deg"
            elif cmd.startswith("AI:RGB:"):
                rgb = cmd[7:].split(",")
                import ten
                ten.set_rgb(int(rgb[0]), int(rgb[1]), int(rgb[2]))
                self.ai_last_cmd = f"RGB {rgb[0]},{rgb[1]},{rgb[2]}"
            elif cmd.startswith("AI:BUZZ:"):
                parts = cmd[8:].split(",")
                freq = max(50, min(5000, int(parts[0])))
                dur = max(10, min(300, int(parts[1])))
                buzzer.tone(freq, dur)
                self.ai_last_cmd = f"BUZZ {freq}Hz"
            elif cmd.startswith("AI:OLED:"):
                rest = cmd[8:]
                sep = rest.find(":")
                if sep > 0 and self.display:
                    y_line = max(0, min(7, int(rest[:sep]))) * 8
                    txt = rest[sep + 1:][:16]
                    self._ai_oled_override = True
                    self.display.fill_rect(0, y_line, 128, 8, 0)
                    self.display.text(txt, 0, y_line, 1)
                    self.display.show()
                    self.ai_last_cmd = txt[:15]
            elif cmd == "AI:CLEAR":
                self._ai_oled_override = False
                if self.display:
                    self.display.fill(0)
                    self.display.show()
                self.ai_last_cmd = "OLED CLEAR"
            elif cmd.startswith("AI:SN:"):
                port = int(cmd.split(":")[2])
                adcs = [self.adc_s1, self.adc_s2, self.adc_s3]
                adc = adcs[port - 1] if 1 <= port <= 3 else None
                pct = int((adc.read() * 100) / 4095) if adc else 0
                self.write_out(f"AI_RES:SN:{port}:{pct}\n")
            elif cmd.startswith("AI:US:"):
                parts = cmd.split(":")
                import ten
                cm = ten.read_ultrasonic(int(parts[2]), int(parts[3]))
                self.write_out(f"AI_RES:US:{cm}\n")
            elif cmd.startswith("AI:I2C_R:"):
                parts = cmd.split(":")
                import ten
                val = ten.i2c_read(int(parts[2]), int(parts[3]), int(parts[4]))
                self.write_out(f"AI_RES:I2C:{val}\n")
            elif cmd.startswith("AI:I2C_W:"):
                parts = cmd.split(":")
                import ten
                ten.i2c_write(int(parts[2]), int(parts[3]), int(parts[4]))
                self.ai_last_cmd = f"I2C W {parts[2]}"
            elif cmd.startswith("AI:DW:"):
                parts = cmd.split(":")
                machine.Pin(int(parts[2]), machine.Pin.OUT).value(int(parts[3]))
                self.ai_last_cmd = f"D{parts[2]}={parts[3]}"
            elif cmd.startswith("AI:DR:"):
                pin = int(cmd.split(":")[2])
                val = machine.Pin(pin, machine.Pin.IN).value()
                self.write_out(f"AI_RES:DR:{pin}:{val}\n")
            elif cmd.startswith("AI:AR:"):
                pin = int(cmd.split(":")[2])
                raw = machine.ADC(machine.Pin(pin)).read()
                self.write_out(f"AI_RES:AR:{pin}:{raw}\n")
        except Exception as e:
            print("MGR: AI cmd error:", e)

    def handle_btn2_long_press(self):
        """BTN2 Long Press (>500ms): Scroll cursor on Motor, Servo & Screensaver pages."""
        if self._in_exec or self.is_uploading:
            return
        if self.current_page == 3: # MOTOR TEST page
            self.motor_cursor = (self.motor_cursor + 1) % 3
            buzzer.tone(1400, 35)
            self.render_active_page()
        elif self.current_page == 4: # SERVO TEST page
            self.servo_cursor = (self.servo_cursor + 1) % 3
            buzzer.tone(1400, 35)
            self.render_active_page()
        elif self.current_page == 7: # SCREENSAVER page
            self.saver_cursor = 1 if self.saver_cursor == 0 else 0
            buzzer.tone(1400, 35)
            self.render_active_page()

    def handle_btn2_page_cycle(self):
        """BTN2: Cycle to Next Page."""
        # Safety: Stop any running motor test when switching pages
        if self.motor_test_running:
            self.motor_test_running = False
            self._stop_all_motors()

        # Safety: Stop any running servo sweep when switching pages
        if self.servo_sweep_running:
            self.servo_sweep_running = False
            self._stop_servo()

        # Safety: Exit AI slave mode when user manually cycles off Page 8
        if self.ai_mode and self.current_page == 8:
            self.ai_mode = False
            self._stop_ai_outputs()
            self.ai_last_cmd = "STANDBY"
            self.write_out("AI_MODE:OFF\n")

        self.current_page = (self.current_page + 1) % self.total_pages
        self.render_active_page()

    def handle_btn1_short_click(self):
        """BTN1 Short Click: Contextual Action per Page (Instant, no double-click delay)."""
        if self._in_exec or self.is_uploading:
            return

        # Page 0: System -> Refresh / chime
        if self.current_page == 0:
            buzzer.play_button()
            self.render_active_page()

        # Page 1: Program -> Start / Stop Script
        elif self.current_page == 1:
            if self.prog_status == "RUNNING":
                self.stop_prog()
            else:
                self.start_prog()

        # Page 2: Battery -> Toggle Low Battery Alarm
        elif self.current_page == 2:
            self.low_batt_alarm_enabled = not self.low_batt_alarm_enabled
            if self.low_batt_alarm_enabled:
                buzzer.tone(1200, 50)
            else:
                buzzer.tone(600, 50)
            self.render_active_page()

        # Page 3: Motor Test -> Run / Stop Selected Motor
        elif self.current_page == 3:
            self.motor_test_running = not self.motor_test_running
            if self.motor_test_running:
                self.motor_test_start_ticks = time.ticks_ms()
                buzzer.play_run()
                spd = self.motor_test_speeds[self.motor_test_spd_idx]
                self._apply_motor_test(self.motor_test_idx, spd)
            else:
                buzzer.play_stop()
                self._stop_all_motors()
            self.render_active_page()

        # Page 4: Servo Test -> Run / Stop Sweep
        elif self.current_page == 4:
            self.servo_sweep_running = not self.servo_sweep_running
            if self.servo_sweep_running:
                self.servo_sweep_start_ticks = time.ticks_ms()
                self.servo_curr_angle = float(self.servo_from)
                self.servo_sweep_dir = 1
                buzzer.play_run()
            else:
                self._stop_servo()
                buzzer.play_stop()
            self.render_active_page()

        # Page 5: Sensors -> Pause / Resume Sampling
        elif self.current_page == 5:
            self.sensor_paused = not self.sensor_paused
            buzzer.play_button()
            self.render_active_page()

        # Page 6: Cyber Runner Game -> Jump / Restart
        elif self.current_page == 6:
            if self.runner_game:
                self.runner_game.on_btn1_action()

        # Page 7: Screensaver Config -> Toggle On/Off or Increment Time
        elif self.current_page == 7:
            if self.saver_cursor == 0:
                self.screensaver_enabled = not self.screensaver_enabled
                buzzer.tone(1400 if self.screensaver_enabled else 700, 40)
            else:
                self.screensaver_timeout_idx = (self.screensaver_timeout_idx + 1) % len(self.screensaver_timeout_options)
                buzzer.play_button()
            self._save_settings()
            self.render_active_page()

        # Page 8: AI Mode -> Toggle Slave Listener ON/OFF
        elif self.current_page == 8:
            self.ai_mode = not self.ai_mode
            if self.ai_mode:
                if self.prog_status == "RUNNING":
                    self.stop_prog()
                self.ai_last_cmd = "LISTENING"
                self.ai_last_cmd_ticks = time.ticks_ms()
                self.ai_wd_tripped = False
                buzzer.play_run()
                self.write_out("AI_MODE:ON\n")
            else:
                self._stop_ai_outputs()
                self.ai_last_cmd = "STANDBY"
                buzzer.play_stop()
                self.write_out("AI_MODE:OFF\n")
            self.render_active_page()

    def handle_btn1_long_press(self):
        """BTN1 Long Press (>500ms): Contextual Option Configuration."""
        if self._in_exec or self.is_uploading:
            return

        # Page 2: Battery -> Toggle Low Battery Alarm
        if self.current_page == 2:
            self.low_batt_alarm_enabled = not self.low_batt_alarm_enabled
            if self.low_batt_alarm_enabled:
                buzzer.tone(1400, 40)
            else:
                buzzer.tone(700, 40)
            self.render_active_page()

        # Page 3: Motor Test
        elif self.current_page == 3:
            if self.motor_cursor == 0:
                self.motor_test_idx = (self.motor_test_idx + 1) % len(_MOTOR_PIN_MAP)
                buzzer.tone(1600, 35)
                if self.motor_test_running:
                    spd = self.motor_test_speeds[self.motor_test_spd_idx]
                    self._apply_motor_test(self.motor_test_idx, spd)
            elif self.motor_cursor == 1:
                self.motor_test_spd_idx = (self.motor_test_spd_idx + 1) % len(self.motor_test_speeds)
                spd = self.motor_test_speeds[self.motor_test_spd_idx]
                buzzer.tone(900 + abs(spd) * 8, 35)
                if self.motor_test_running:
                    self._apply_motor_test(self.motor_test_idx, spd)
            else:
                self.motor_test_freq_idx = (self.motor_test_freq_idx + 1) % len(self.motor_test_freqs)
                buzzer.tone(1100 + self.motor_test_freq_idx * 100, 35)
                if self.motor_test_running:
                    spd = self.motor_test_speeds[self.motor_test_spd_idx]
                    self._apply_motor_test(self.motor_test_idx, spd)
            self.render_active_page()

        # Page 4: Servo Test
        elif self.current_page == 4:
            if self.servo_cursor == 0:
                self.servo_idx = 1 if self.servo_idx == 0 else 0
                buzzer.tone(1500, 35)
            elif self.servo_cursor == 1:
                self.servo_from = (self.servo_from + 10) % 190
                buzzer.tone(900 + self.servo_from * 5, 30)
                pin = hardware.S1 if self.servo_idx == 0 else hardware.S2
                self._set_servo_angle(pin, self.servo_from)
            elif self.servo_cursor == 2:
                self.servo_to = (self.servo_to + 10) % 190
                buzzer.tone(900 + self.servo_to * 5, 30)
                pin = hardware.S1 if self.servo_idx == 0 else hardware.S2
                self._set_servo_angle(pin, self.servo_to)
            self.render_active_page()

        # Page 5: Sensors
        elif self.current_page == 5:
            self.sensor_view_idx = (self.sensor_view_idx + 1) % 4
            buzzer.tone(1800, 40)
            self.render_active_page()

        # Page 7: Screensaver -> Switch Cursor between Mode and Time
        elif self.current_page == 7:
            self.saver_cursor = 1 if self.saver_cursor == 0 else 0
            buzzer.tone(1500, 35)
            self.render_active_page()

    def poll_buttons(self):
        """High-responsiveness physical button polling state machine."""
        now = time.ticks_ms()

        # If screensaver is active, any button press wakes up immediately
        if self.is_screensaver:
            btn1_val = self.btn_start.value()
            btn2_val = self.btn_screen.value()
            if btn1_val == 0 or btn2_val == 0:
                self.wake_from_screensaver()
                return

        # BTN2: Page Switch & Scroll Button (Active Low, VN / GPIO 39)
        btn2_val = self.btn_screen.value()
        if btn2_val == 0:
            self.last_activity_ticks = now
            if not self.btn2_down:
                self.btn2_down = True
                self.btn2_press_tick = now
                self.btn2_long_triggered = False
                buzzer.play_nav() # Instant sound on pressing Next Screen button
            else:
                if not self.btn2_long_triggered and time.ticks_diff(now, self.btn2_press_tick) > 500:
                    self.btn2_long_triggered = True
                    self.handle_btn2_long_press()
        else:
            if self.btn2_down:
                self.btn2_down = False
                if not self.btn2_long_triggered:
                    dur = time.ticks_diff(now, self.btn2_press_tick)
                    if dur > 25:
                        self.handle_btn2_page_cycle()

        # BTN1: Contextual Action Button (Active Low, VP / GPIO 36)
        if not self._in_exec and not self.is_uploading:
            btn1_val = self.btn_start.value()
            if btn1_val == 0:
                self.last_activity_ticks = now
                if not self.btn1_down:
                    self.btn1_down = True
                    self.btn1_press_tick = now
                    self.btn1_long_triggered = False
                else:
                    if not self.btn1_long_triggered and time.ticks_diff(now, self.btn1_press_tick) > 500:
                        self.btn1_long_triggered = True
                        self.handle_btn1_long_press()
            else:
                if self.btn1_down:
                    self.btn1_down = False
                    if not self.btn1_long_triggered:
                        dur = time.ticks_diff(now, self.btn1_press_tick)
                        if dur > 40:
                            self.handle_btn1_short_click()

    def poll_ui(self):
        """Dynamic UI refresh rate according to state."""
        now = time.ticks_ms()

        # Non-blocking connection/disconnection buzzer notification (safe from BLE IRQ)
        if self._pending_notify:
            ev = self._pending_notify
            self._pending_notify = None
            if ev == "CONN":
                buzzer.play_connect()
            elif ev == "DISC":
                if self.ai_mode:
                    self.ai_mode = False
                    self._stop_ai_outputs()
                    self.ai_last_cmd = "STANDBY"
                buzzer.play_disconnect()

        game_active = (self.current_page == 6 and self.runner_game and self.runner_game.state == "PLAYING")
        if self.motor_test_running or self.servo_sweep_running or self._in_exec or self.is_uploading or self.prog_status == "RUNNING" or game_active or self.ai_mode:
            self.last_activity_ticks = now

        # AI Mode safety watchdog (1.5s timeout stops motors if browser disconnects)
        if self.ai_mode and self._ai_motor_pwms:
            if time.ticks_diff(now, self.ai_last_cmd_ticks) > 1500:
                self._stop_ai_outputs()
                self.ai_wd_tripped = True
                self.ai_last_cmd = "WD STOP"

        # Charging animation takes priority even if screensaver was running
        if self._chg_anim_until and not self._in_exec and not self.is_uploading:
            if time.ticks_diff(self._chg_anim_until, now) > 0:
                if time.ticks_diff(now, self.last_ui_refresh) >= 50:
                    self.last_ui_refresh = now
                    self.render_charging_anim()
                return
            else:
                self._chg_anim_until = 0
                self.is_screensaver = False
                self.last_activity_ticks = now
                self.render_active_page()

        # Idle timeout for screensaver (configurable ON/OFF and duration)
        if getattr(self, 'screensaver_enabled', True) and not self.is_screensaver and not self._in_exec and not self.is_uploading and self.prog_status != "RUNNING" and not self.motor_test_running and not self.servo_sweep_running and not game_active:
            timeout_ms = self.screensaver_timeout_options[self.screensaver_timeout_idx]
            if time.ticks_diff(now, self.last_activity_ticks) >= timeout_ms:
                self.is_screensaver = True
                if self.screensaver:
                    self.screensaver.start_random()

        if self.is_screensaver:
            if self.screensaver and time.ticks_diff(now, self.last_ui_refresh) >= 60:
                self.last_ui_refresh = now
                self.screensaver.update()
            return

        # Motor auto-stop timeout
        if self.motor_test_running:
            if time.ticks_diff(now, self.motor_test_start_ticks) > 15000:
                self.motor_test_running = False
                self._stop_all_motors()
                buzzer.play_stop()
                self.render_active_page()

        # Servo sweep update
        if self.servo_sweep_running:
            if time.ticks_diff(now, self.servo_sweep_start_ticks) > 30000:
                self.servo_sweep_running = False
                self._stop_servo()
                buzzer.play_stop()
                self.render_active_page()
            else:
                step_amt = 4 if self.servo_to >= self.servo_from else -4
                self.servo_curr_angle += (step_amt * self.servo_sweep_dir)
                low = min(self.servo_from, self.servo_to)
                high = max(self.servo_from, self.servo_to)
                if self.servo_curr_angle >= high:
                    self.servo_curr_angle = float(high)
                    self.servo_sweep_dir = -1
                elif self.servo_curr_angle <= low:
                    self.servo_curr_angle = float(low)
                    self.servo_sweep_dir = 1
                
                pin = hardware.S1 if self.servo_idx == 0 else hardware.S2
                self._set_servo_angle(pin, int(self.servo_curr_angle))

        is_fast_page = (self.current_page == 0) or (self.current_page == 5 and not self.sensor_paused) or self.motor_test_running or self.servo_sweep_running or (self.current_page == 6) or (self.current_page == 8 and self.ai_mode)
        refresh_rate = 50 if self.current_page == 6 else (30 if self.servo_sweep_running else (250 if self.current_page == 8 else (150 if is_fast_page else 500)))

        if time.ticks_diff(now, self.last_ui_refresh) >= refresh_rate:
            self.last_ui_refresh = now
            if not self._in_exec and not self.is_uploading:
                self.render_active_page()

    def start(self):
        print("MGR: System Started.")

    def write_out(self, data):
        """Sends data out over BLE, WiFi WebSocket, and USB Serial."""
        if not data:
            return
        payload = data if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        text = payload.decode("utf-8", "ignore")
        if self.wifi_mgr:
            try:
                self.wifi_mgr.send_broadcast(payload)
            except Exception:
                pass
        # BLE Console transmission:
        # Note: If ble_mgr has dupterm attached to sys.stdout, sys.stdout.write(text)
        # already routes through BLEStream.write() -> send_console().
        # Only call send_console directly if dupterm is not attached to avoid duplicate echo.
        has_dupterm = bool(self.ble_mgr and getattr(self.ble_mgr, 'stream', None))
        if self.ble_mgr and getattr(self.ble_mgr, 'is_connected', False) and not has_dupterm:
            try:
                self.ble_mgr.send_console(payload)
            except Exception:
                pass
        if getattr(self, 'serial_active', True):
            try:
                sys.stdout.write(text)
            except Exception:
                pass

    def send_ble_data(self, data):
        """Send raw console bytes over BLE characteristic."""
        if self.ble_mgr:
            try:
                self.ble_mgr.send_console(data)
            except Exception:
                pass

    def ingest_data(self, data_chunk, source="SERIAL"):
        """Central parser for lines/commands coming from Serial, BLE, or WiFi."""
        if source == "BLE":
            buf = self._ble_buf
        elif source == "WIFI":
            buf = self._wifi_buf
        else:
            buf = self._serial_buf

        if len(buf) > 8192:
            buf[:] = bytearray()
        buf.extend(data_chunk)

        if b'\n' not in buf:
            return

        parts = buf.split(b'\n')
        buf[:] = parts.pop()

        for line_bytes in parts:
            try:
                line_str = line_bytes.decode("utf-8").rstrip("\r")
            except Exception:
                line_str = ""

            self._process_command_or_line(line_str, line_bytes)

    def _process_command_or_line(self, line_str, raw_bytes):
        cmd = line_str.strip()

        # Handle Protocol Control Commands
        if cmd == "CLEAR":
            if self._upload_file:
                try: self._upload_file.close()
                except Exception: pass
                self._upload_file = None
            self.is_uploading = False
            self.write_out("STATUS:READY\n")
            self.render_active_page()

        elif cmd == "STOP":
            self.stop_prog()
            self.write_out("STATUS:STOPPED\n")

        elif cmd == "START" or cmd == "RUN":
            self.start_prog()
            self.write_out("STATUS:RUNNING\n")

        elif cmd == "SYNC":
            self.write_out(f"STATUS:{self.prog_status}\n")
            self.poll_power_telemetry(force=True)

        elif cmd == "SERIAL_ON":
            self.serial_active = True
            if not self._serial_connected:
                self._serial_connected = True
                self._pending_notify = "CONN"
            self.write_out("SERIAL:ON\n")

        elif cmd == "DISCONNECT":
            self._serial_connected = False
            self._pending_notify = "DISC"

        elif cmd == "PAGE":
            self.handle_btn2_page_cycle()

        elif cmd == "AI_MODE:ON":
            if self.prog_status == "RUNNING":
                self.stop_prog()
            self.ai_mode = True
            self.current_page = 8
            self.is_screensaver = False
            self.ai_last_cmd = "LISTENING"
            self.ai_last_cmd_ticks = time.ticks_ms()
            self.ai_wd_tripped = False
            self._ai_oled_override = False
            buzzer.play_run()
            self.write_out("AI_MODE:ON\n")
            self.render_active_page()

        elif cmd == "AI_MODE:OFF":
            self.ai_mode = False
            self._stop_ai_outputs()
            self.ai_last_cmd = "STANDBY"
            buzzer.play_stop()
            self.write_out("AI_MODE:OFF\n")
            self.render_active_page()

        elif cmd.startswith("AI:"):
            if not self.ai_mode:
                if self.prog_status == "RUNNING":
                    self.stop_prog()
                self.ai_mode = True
                self.current_page = 8
                self.is_screensaver = False
            self._handle_ai_command(cmd)

        elif cmd.startswith("BEGIN_UPLOAD"):
            # Format: BEGIN_UPLOAD:total_lines:filename
            parts = cmd.split(":")
            total_lines = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            filename = parts[2] if len(parts) > 2 and parts[2] else "app.py"

            self._upload_total_lines = total_lines
            self._upload_current_line = 0
            self._upload_target_file = filename
            self.active_filename = filename
            self._save_settings()
            self.is_uploading = True

            if self._upload_file:
                try: self._upload_file.close()
                except Exception: pass

            try:
                self._upload_file = open(filename, "w")
            except Exception as e:
                print(f"MGR: Upload open error: {e}")
                self.write_out("UPLOAD:ERR\n")
                return

            # Respond immediately to client so handshake succeeds with zero latency
            self.write_out("UPLOAD:READY\n")

            if self.display:
                try:
                    d = self.display
                    d.fill(0)
                    d.fill_rect(0, 0, 128, 12, 1)
                    d.text("DOWNLOADING", 18, 2, 0)
                    d.text(f"FILE: {filename[:10]}", 6, 22, 1)
                    d.text("0%", 56, 38, 1)
                    d.rect(14, 52, 100, 8, 1)
                    d.show()
                except Exception:
                    pass

        elif self.is_uploading and self._upload_file:
            # Write line of code to target file
            try:
                self._upload_file.write(line_str + "\n")
                self._upload_current_line += 1

                pct = 100
                if self._upload_total_lines > 0:
                    pct = min(100, int((self._upload_current_line / self._upload_total_lines) * 100))

                now = time.ticks_ms()
                is_done = (self._upload_total_lines > 0 and self._upload_current_line >= self._upload_total_lines)

                # Throttle display refresh to at most once per 200ms or on completion
                if self.display and (time.ticks_diff(now, self._last_upload_ui_update) >= 200 or is_done):
                    self._last_upload_ui_update = now
                    try:
                        d = self.display
                        d.fill(0)
                        d.fill_rect(0, 0, 128, 12, 1)
                        d.text("DOWNLOADING", 18, 2, 0)
                        pct_s = f"{pct}%"
                        px = max(0, (128 - len(pct_s) * 8) // 2)
                        d.text(pct_s, px, 24, 1)
                        d.text(f"{self._upload_current_line}/{self._upload_total_lines}", 36, 38, 1)
                        d.rect(14, 52, 100, 8, 1)
                        fill_w = int(pct * 96 / 100)
                        if fill_w > 0:
                            d.fill_rect(16, 54, fill_w, 4, 1)
                        d.show()
                    except Exception:
                        pass

                self.write_out("UPLOAD:OK\n")

                if is_done:
                    self._upload_file.close()
                    self._upload_file = None
                    self.is_uploading = False
                    self.write_out("UPLOAD:DONE\n")
                    buzzer.tone(1500, 60)
                    self.render_active_page()

            except Exception as e:
                print(f"MGR: Upload write error: {e}")
                self.write_out("UPLOAD:ERR\n")

    def poll_serial(self):
        """Poll incoming serial stream and WiFi socket without blocking."""
        if self.wifi_mgr:
            try:
                self.wifi_mgr.poll()
            except Exception:
                pass
        events = self._poller.poll(0)
        if events:
            self.record_activity()
            try:
                chunk = sys.stdin.read(1)
                while chunk:
                    self.ingest_data(chunk.encode("utf-8"), source="SERIAL")
                    if not self._poller.poll(0):
                        break
                    chunk = sys.stdin.read(1)
            except Exception:
                pass

    @staticmethod
    def _voltage_to_pct(volts):
        """Piecewise 2S Li-ion (6.0V - 8.4V) state-of-charge curve."""
        if volts <= 6.00:
            return 0
        if volts >= 8.40:
            return 100
        curve = (
            (6.00, 0),
            (6.40, 5),
            (6.80, 15),
            (7.10, 30),
            (7.30, 45),
            (7.45, 55),
            (7.60, 65),
            (7.80, 78),
            (8.00, 88),
            (8.20, 95),
            (8.40, 100),
        )
        for i in range(len(curve) - 1):
            v0, p0 = curve[i]
            v1, p1 = curve[i + 1]
            if v0 <= volts <= v1:
                return int(round(p0 + (volts - v0) * (p1 - p0) / (v1 - v0)))
        return 0

    def poll_power_telemetry(self, force=False):
        """Read voltage/current with smoothing & hysteresis, update live stats, and broadcast telemetry."""
        if self.is_uploading and not force:
            return
        now = time.ticks_ms()
        if force or time.ticks_diff(now, self.last_power_telemetry) >= 2000:
            self.last_power_telemetry = now
            try:
                if self.ina219:
                    raw_volts = self.ina219.get_bus_voltage_V()
                    raw_ma = self.ina219.get_current_mA()
                else:
                    sn4_pin = getattr(hardware, 'SN4', None)
                    if sn4_pin is not None:
                        adc = machine.ADC(machine.Pin(sn4_pin))
                        raw = adc.read()
                        raw_volts = (raw / 4095.0) * 3.3 * 4.0
                    else:
                        raw_volts = 0.0
                    raw_ma = 0.0

                # Exponential Moving Average (EMA) smoothing to suppress load ripples
                if not self._batt_initialized or self._smooth_volts is None:
                    self._smooth_volts = raw_volts
                    self._smooth_ma = raw_ma
                else:
                    # Faster response for large real changes (e.g. charger plugged in)
                    alpha_v = 0.5 if abs(raw_volts - self._smooth_volts) > 0.5 else 0.15
                    self._smooth_volts = (1.0 - alpha_v) * self._smooth_volts + alpha_v * raw_volts
                    self._smooth_ma = 0.7 * self._smooth_ma + 0.3 * raw_ma

                volts = round(self._smooth_volts, 2)
                current_ma = round(self._smooth_ma, 1)
                power_w = round(volts * (current_ma / 1000.0), 2)

                target_pct = self._voltage_to_pct(volts)

                # Hysteresis (2% deadband) & +/-1% slew-rate limit to eliminate flickering
                if not self._batt_initialized:
                    pct = target_pct
                    self._batt_initialized = True
                else:
                    diff = target_pct - self.last_pct
                    if abs(diff) >= 2:
                        step = 1 if diff > 0 else -1
                        if abs(diff) > 15:
                            pct = target_pct
                        else:
                            pct = self.last_pct + step
                    else:
                        pct = self.last_pct

                self.last_volts = volts
                self.last_pct   = pct
                self.last_ma    = current_ma

                # Intelligent Multi-Signal Charger Detection (2S Li-ion + INA219)
                was_charging = self.is_charging
                prev_v = self._chg_prev_volts
                dv = (raw_volts - prev_v) if prev_v is not None else 0.0
                self._chg_prev_volts = raw_volts

                if dv >= 0.012:
                    self._chg_rise_count = min(10, self._chg_rise_count + 1)
                    self._chg_fall_count = 0
                elif dv <= -0.015:
                    self._chg_fall_count = min(10, self._chg_fall_count + 1)
                    self._chg_rise_count = 0
                else:
                    self._chg_rise_count = max(0, self._chg_rise_count - 1)
                    self._chg_fall_count = max(0, self._chg_fall_count - 1)

                idle_hw = (
                    self.prog_status != "RUNNING"
                    and not self.motor_test_running
                    and not self.servo_sweep_running
                    and not self.ai_mode
                )
                if not idle_hw:
                    self._hw_active_until = time.ticks_add(now, 12000)
                in_cooldown = self._hw_active_until and time.ticks_diff(self._hw_active_until, now) > 0

                # Signal 1: Direct charge current into battery (negative or high idle positive depending on shunt polarity)
                if self.ina219 and (raw_ma < -35.0 or (idle_hw and raw_ma > 320.0)):
                    self.is_charging = True
                # Signal 2: Float full voltage (>= 8.38V) or voltage jump when no INA219 and not in motor-recovery cooldown
                elif raw_volts >= 8.38 or (not self.ina219 and not in_cooldown and prev_v is not None and dv >= 0.14):
                    self.is_charging = True
                # Signal 3: Sustained upward voltage trend when no INA219 and not in motor-recovery cooldown
                elif not self.ina219 and not in_cooldown and self._chg_rise_count >= 3 and raw_volts > 6.5:
                    self.is_charging = True
                # Unplug / Discharge Debounce
                elif self.is_charging:
                    low_idle_curr = idle_hw and (-5.0 <= raw_ma < 260.0) and raw_volts < 8.34
                    discharging_curr = (not self.ina219) or (raw_ma >= -5.0 and (not idle_hw or raw_ma < 260.0))
                    dropped_from_peak = (self._chg_peak_volts - raw_volts) >= 0.12
                    if low_idle_curr and self._chg_fall_count >= 1:
                        self.is_charging = False
                    elif discharging_curr and ((dropped_from_peak and raw_volts < 8.30) or (self._chg_fall_count >= 3 and raw_volts < 8.28)):
                        self.is_charging = False

                if self.is_charging:
                    if raw_volts > self._chg_peak_volts:
                        self._chg_peak_volts = raw_volts
                    self.is_full_charged = (volts >= 8.36 and abs(raw_ma) < 45.0)
                else:
                    self._chg_peak_volts = 0.0
                    self.is_full_charged = False

                if not was_charging and self.is_charging:
                    self._chg_anim_start = now
                    self._chg_anim_until = time.ticks_add(now, 4000)
                    self.is_screensaver = False
                    self.last_activity_ticks = now
                    if not self._in_exec and not self.ai_mode:
                        try:
                            buzzer.play_connect()
                        except Exception:
                            pass

                # Low-Battery Warning Alarm for 2S Li-ion (suppressed while charging):
                if not self.is_charging and self.low_batt_alarm_enabled and 4.5 < volts < 6.8:
                    if time.ticks_diff(now, self.last_low_batt_beep) > 12000:
                        self.last_low_batt_beep = now
                        buzzer.tone(440, 50)
                        time.sleep_ms(30)
                        buzzer.tone(440, 50)

                chg_int = 1 if self.is_charging else 0
                # Send Dual Telemetry format for universal App compatibility
                telemetry_json = f"POWER:{{\"v\":{volts},\"pct\":{pct},\"ma\":{current_ma},\"p\":{power_w},\"chg\":{chg_int}}}\n"
                telemetry_raw  = f"POWER:V={volts},I={current_ma},P={power_w},B={pct},CHG={chg_int}\n"
                
                self.write_out(telemetry_json)
                self.write_out(telemetry_raw)
            except Exception:
                pass

    def start_prog(self):
        """Safely starts script execution, with zero-freeze guard if script is missing."""
        if self.is_uploading:
            return

        target_file = getattr(self, 'active_filename', 'app.py')
        try:
            fsize = os.stat(target_file)[6]
        except Exception:
            target_file = 'app.py'
            try:
                fsize = os.stat('app.py')[6]
            except Exception:
                fsize = 0

        if fsize <= 0:
            print("MGR: Start aborted — script not found or empty!")
            self.prog_status = "STOPPED"
            self._in_exec = False
            self.last_error = "NO CODE"
            buzzer.play_error()
            self.write_out("ERR:No code uploaded\n")
            self.write_out("STATUS:STOPPED\n")
            self.render_active_page()
            return

        self.prog_status = "RUNNING"
        self.exec_start_ticks = time.ticks_ms()
        self._in_exec = True
        buzzer.play_run()
        self.write_out("STATUS:RUNNING\n")
        print(f"MGR: Program Execution Started (Session {self.exec_start_ticks})")
        self.show_running_screen()

    def stop_prog(self, err=None, hold_display_ms=0):
        self.prog_status = "STOPPED"
        self._in_exec = False
        self.last_error = str(err) if err else None
        buzzer.play_stop()
        self.write_out("STATUS:STOPPED\n")
        print("MGR: Program Execution Stopped.")

        # Safety reset for motor, servo, and RGB LED outputs immediately
        self._stop_all_motors()
        self._stop_servo()
        try:
            import ten
            ten.rgb_off()
        except Exception:
            pass

        # Hold current display contents (e.g. error message) before restoring default UI
        if hold_display_ms > 0:
            time.sleep_ms(hold_display_ms)

        # Return to currently active page
        if self.display and not self.is_uploading:
            self.render_active_page()

# Global Singleton Manager instance
manager = StoreManager()

def start():
    if manager:
        manager.start()
