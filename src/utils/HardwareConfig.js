export const PINS = {
    servos: {
        s1: 18,
        s2: 19,
    },
    buzzer: 33,
    ws2812: 15,
    buttons: {
        btn1: 36,
        btn2: 39,
    },
    uart2: {
        rx: 16,
        tx: 17,
    },
    ultrasonic: {
        trig: 17,
        echo: 16,
    },
    sensors: {
        sn1: 34,
        sn2: 35,
        sn3: 32,
    },
    motors: {
        m1_in1: 13,
        m1_in2: 14,
        m2_in1: 27,
        m2_in2: 26,
        m3_in1: 25,
        m3_in2: 23,
    },
    outputs: {
        out1: 4,
        out2: 5,
    },
    i2c: {
        sda: 21,
        scl: 22,
    },
};

export const PIN_LABELS = {
    18: 'D18 (Servo 1)',
    19: 'D19 (Servo 2)',
    33: 'D33 (Buzzer)',
    15: 'D15 (WS2812B RGB)',
    34: 'D34 (Sensor 1)',
    35: 'D35 (Sensor 2)',
    32: 'D32 (Sensor 3)',
    13: 'D13 (M1 IN1)',
    14: 'D14 (M1 IN2)',
    27: 'D27 (M2 IN1)',
    26: 'D26 (M2 IN2)',
    25: 'D25 (M3 IN1)',
    23: 'D23 (M3 IN2)',
    4: 'D4 (Output 1)',
    5: 'D5 (Output 2)',
    16: 'D16 (UART2 RX / Echo)',
    17: 'D17 (UART2 TX / Trig)',
    36: 'D36 / VP (BTN1 Start)',
    39: 'D39 / VN (BTN2 Screen)',
    21: 'D21 (I2C SDA)',
    22: 'D22 (I2C SCL)',
};
