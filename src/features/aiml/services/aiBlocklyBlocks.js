import * as Blockly from 'blockly';
import { pythonGenerator } from 'blockly/python';
import { javascriptGenerator } from 'blockly/javascript';

const AI_BLOCK_TASK_MAP = {
    ai_face_count: 'face',
    ai_face_emotion: 'face',
    ai_eye_state: 'face',
    ai_finger_count: 'hand',
    ai_hand_gesture: 'hand',
    ai_object_label: 'object',
    ai_qr_text: 'qr',
    ai_ocr_text: 'ocr',
    ai_color_detect: 'color',
    ai_voice_command: 'voice',
    ai_voice_heard: 'voice',
    ai_speak: 'speak',
};

export function detectUsedAiTasks(workspace) {
    const tasks = new Set();
    if (!workspace) return tasks;

    const isBlockActive = (block) => {
        let cur = block;
        while (cur) {
            if (typeof cur.isEnabled === 'function' && !cur.isEnabled()) return false;
            cur = cur.getParent();
        }
        return true;
    };

    const topBlocks = workspace.getTopBlocks(false);
    const sketch = topBlocks.find((b) => b.type === 'robot_sketch');
    const candidateBlocks = sketch
        ? sketch.getDescendants(false)
        : workspace.getAllBlocks(false);

    for (const b of candidateBlocks) {
        const t = AI_BLOCK_TASK_MAP[b.type];
        if (!t) continue;
        // Ignore orphan value/boolean reporter blocks not plugged into any parent block
        if (b.outputConnection && !b.getParent()) continue;
        if (!isBlockActive(b)) continue;
        tasks.add(t);
    }
    return tasks;
}

export const defineAiBlocksAndJsGenerators = () => {
    // --- AI VISION & VOICE BLOCKS ---
    Blockly.Blocks['ai_face_count'] = {
        init: function () {
            this.appendDummyInput().appendField("Face Count");
            this.setOutput(true, "Number");
            this.setColour('#7C3AED');
            this.setTooltip("Number of faces detected in camera (0 or 1).");
        }
    };
    pythonGenerator.forBlock['ai_face_count'] = () => ['0', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_face_count'] = () => ['(ai.faceCount || 0)', javascriptGenerator.ORDER_ATOMIC];

    Blockly.Blocks['ai_face_emotion'] = {
        init: function () {
            this.appendDummyInput()
                .appendField("Face Emotion is")
                .appendField(new Blockly.FieldDropdown([
                    ["HAPPY", "HAPPY"],
                    ["SURPRISED", "SURPRISED"],
                    ["ANGRY", "ANGRY"],
                    ["SAD", "SAD"],
                    ["NEUTRAL", "NEUTRAL"],
                    ["NONE", "NONE"],
                ]), "EMOTION");
            this.setOutput(true, "Boolean");
            this.setColour('#7C3AED');
        }
    };
    pythonGenerator.forBlock['ai_face_emotion'] = () => ['False', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_face_emotion'] = (b) => [`(ai.faceEmotion === '${b.getFieldValue('EMOTION')}')`, javascriptGenerator.ORDER_EQUALITY];

    Blockly.Blocks['ai_eye_state'] = {
        init: function () {
            this.appendDummyInput()
                .appendField("Eye State is")
                .appendField(new Blockly.FieldDropdown([
                    ["OPEN", "OPEN"],
                    ["BLINK", "BLINK"],
                    ["LEFT", "LEFT"],
                    ["RIGHT", "RIGHT"],
                    ["NONE", "NONE"],
                ]), "EYE");
            this.setOutput(true, "Boolean");
            this.setColour('#7C3AED');
        }
    };
    pythonGenerator.forBlock['ai_eye_state'] = () => ['False', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_eye_state'] = (b) => [`(ai.eyeState === '${b.getFieldValue('EYE')}')`, javascriptGenerator.ORDER_EQUALITY];

    const COCO_OBJECT_OPTIONS = [
        ["ANY OBJECT", "ANY"],
        ["PERSON", "PERSON"],
        ["CELL PHONE", "CELL PHONE"],
        ["BOTTLE", "BOTTLE"],
        ["CUP", "CUP"],
        ["BOOK", "BOOK"],
        ["LAPTOP", "LAPTOP"],
        ["CHAIR", "CHAIR"],
        ["CAR", "CAR"],
        ["CAT", "CAT"],
        ["DOG", "DOG"],
        ["SPORTS BALL", "SPORTS BALL"],
        ["APPLE", "APPLE"],
        ["BANANA", "BANANA"],
        ["ORANGE", "ORANGE"],
        ["BACKPACK", "BACKPACK"],
        ["HANDBAG", "HANDBAG"],
        ["KEYBOARD", "KEYBOARD"],
        ["MOUSE", "MOUSE"],
        ["REMOTE", "REMOTE"],
        ["TV", "TV"],
        ["SCISSORS", "SCISSORS"],
        ["CLOCK", "CLOCK"],
        ["TEDDY BEAR", "TEDDY BEAR"],
        ["BICYCLE", "BICYCLE"],
        ["MOTORCYCLE", "MOTORCYCLE"],
        ["BUS", "BUS"],
        ["TRUCK", "TRUCK"],
        ["TRAFFIC LIGHT", "TRAFFIC LIGHT"],
        ["STOP SIGN", "STOP SIGN"],
        ["AIRPLANE", "AIRPLANE"],
        ["TRAIN", "TRAIN"],
        ["BOAT", "BOAT"],
        ["FIRE HYDRANT", "FIRE HYDRANT"],
        ["PARKING METER", "PARKING METER"],
        ["BENCH", "BENCH"],
        ["BIRD", "BIRD"],
        ["HORSE", "HORSE"],
        ["SHEEP", "SHEEP"],
        ["COW", "COW"],
        ["ELEPHANT", "ELEPHANT"],
        ["BEAR", "BEAR"],
        ["ZEBRA", "ZEBRA"],
        ["GIRAFFE", "GIRAFFE"],
        ["UMBRELLA", "UMBRELLA"],
        ["TIE", "TIE"],
        ["SUITCASE", "SUITCASE"],
        ["FRISBEE", "FRISBEE"],
        ["SKIS", "SKIS"],
        ["SNOWBOARD", "SNOWBOARD"],
        ["KITE", "KITE"],
        ["BASEBALL BAT", "BASEBALL BAT"],
        ["BASEBALL GLOVE", "BASEBALL GLOVE"],
        ["SKATEBOARD", "SKATEBOARD"],
        ["SURFBOARD", "SURFBOARD"],
        ["TENNIS RACKET", "TENNIS RACKET"],
        ["WINE GLASS", "WINE GLASS"],
        ["FORK", "FORK"],
        ["KNIFE", "KNIFE"],
        ["SPOON", "SPOON"],
        ["BOWL", "BOWL"],
        ["SANDWICH", "SANDWICH"],
        ["BROCCOLI", "BROCCOLI"],
        ["CARROT", "CARROT"],
        ["HOT DOG", "HOT DOG"],
        ["PIZZA", "PIZZA"],
        ["DONUT", "DONUT"],
        ["CAKE", "CAKE"],
        ["COUCH", "COUCH"],
        ["POTTED PLANT", "POTTED PLANT"],
        ["BED", "BED"],
        ["DINING TABLE", "DINING TABLE"],
        ["TOILET", "TOILET"],
        ["MICROWAVE", "MICROWAVE"],
        ["OVEN", "OVEN"],
        ["TOASTER", "TOASTER"],
        ["SINK", "SINK"],
        ["REFRIGERATOR", "REFRIGERATOR"],
        ["VASE", "VASE"],
        ["HAIR DRIER", "HAIR DRIER"],
        ["TOOTHBRUSH", "TOOTHBRUSH"],
        ["NONE", "NONE"],
    ];

    Blockly.Blocks['ai_finger_count'] = {
        init: function () {
            this.appendDummyInput()
                .appendField("Finger / Hand is")
                .appendField(new Blockly.FieldDropdown([
                    ["1 Finger", "1"],
                    ["2 Fingers", "2"],
                    ["3 Fingers", "3"],
                    ["4 Fingers", "4"],
                    ["5 Fingers", "5"],
                    ["0 (Fist)", "FIST"],
                    ["Inner Palm", "INNER_PALM"],
                    ["Outer Palm", "OUTER_PALM"],
                    ["Any Hand", "ANY"],
                ]), "MODE");
            this.setOutput(true, "Boolean");
            this.setColour('#7C3AED');
            this.setTooltip("Check finger count (1-5), fist, inner palm, or outer palm.");
        }
    };
    pythonGenerator.forBlock['ai_finger_count'] = () => ['False', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_finger_count'] = (b) => {
        const mode = b.getFieldValue('MODE');
        if (mode === 'FIST') return ["(ai.fingerCount === 0 && ai.handGesture === 'FIST')", javascriptGenerator.ORDER_LOGICAL_AND];
        if (mode === 'INNER_PALM') return ["(ai.palmSide === 'INNER_PALM')", javascriptGenerator.ORDER_EQUALITY];
        if (mode === 'OUTER_PALM') return ["(ai.palmSide === 'OUTER_PALM')", javascriptGenerator.ORDER_EQUALITY];
        if (mode === 'ANY') return ["(ai.handGesture !== 'NONE')", javascriptGenerator.ORDER_EQUALITY];
        return [`(ai.fingerCount === ${Number(mode) || 0})`, javascriptGenerator.ORDER_EQUALITY];
    };

    Blockly.Blocks['ai_hand_gesture'] = {
        init: function () {
            this.appendDummyInput()
                .appendField("Hand Gesture is")
                .appendField(new Blockly.FieldDropdown([
                    ["OPEN", "OPEN"],
                    ["FIST", "FIST"],
                    ["INNER_PALM", "INNER_PALM"],
                    ["OUTER_PALM", "OUTER_PALM"],
                    ["THUMBS_UP", "THUMBS_UP"],
                    ["THUMBS_DOWN", "THUMBS_DOWN"],
                    ["PEACE", "PEACE"],
                    ["POINT", "POINT"],
                    ["NONE", "NONE"],
                ]), "GESTURE");
            this.setOutput(true, "Boolean");
            this.setColour('#7C3AED');
        }
    };
    pythonGenerator.forBlock['ai_hand_gesture'] = () => ['False', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_hand_gesture'] = (b) => {
        const g = b.getFieldValue('GESTURE');
        if (g === 'INNER_PALM' || g === 'OUTER_PALM') {
            return [`(ai.palmSide === '${g}')`, javascriptGenerator.ORDER_EQUALITY];
        }
        return [`(ai.handGesture === '${g}')`, javascriptGenerator.ORDER_EQUALITY];
    };

    Blockly.Blocks['ai_object_label'] = {
        init: function () {
            this.appendDummyInput()
                .appendField("Object Detected is")
                .appendField(new Blockly.FieldDropdown(COCO_OBJECT_OPTIONS), "OBJECT");
            this.setOutput(true, "Boolean");
            this.setColour('#7C3AED');
            this.setTooltip("Check if the selected COCO trained object class is detected.");
        }
    };
    pythonGenerator.forBlock['ai_object_label'] = () => ['False', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_object_label'] = (b) => {
        const obj = b.getFieldValue('OBJECT');
        if (obj === 'ANY') {
            return ["(!!ai.objectLabel && ai.objectLabel !== 'NONE')", javascriptGenerator.ORDER_LOGICAL_AND];
        }
        return [`(ai.objectLabel === '${obj}')`, javascriptGenerator.ORDER_EQUALITY];
    };

    Blockly.Blocks['ai_color_detect'] = {
        init: function () {
            this.appendDummyInput()
                .appendField("Colour is")
                .appendField(new Blockly.FieldDropdown([
                    ["RED", "RED"],
                    ["GREEN", "GREEN"],
                    ["BLUE", "BLUE"],
                    ["YELLOW", "YELLOW"],
                    ["ORANGE", "ORANGE"],
                    ["PURPLE", "PURPLE"],
                    ["WHITE", "WHITE"],
                    ["BLACK", "BLACK"],
                ]), "COLOR");
            this.setOutput(true, "Boolean");
            this.setColour('#7C3AED');
        }
    };
    pythonGenerator.forBlock['ai_color_detect'] = () => ['False', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_color_detect'] = (b) => [`(ai.colorName === '${b.getFieldValue('COLOR')}')`, javascriptGenerator.ORDER_EQUALITY];

    Blockly.Blocks['ai_qr_text'] = {
        init: function () {
            this.appendDummyInput().appendField("QR Code Text");
            this.setOutput(true, "String");
            this.setColour('#7C3AED');
        }
    };
    pythonGenerator.forBlock['ai_qr_text'] = () => ['""', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_qr_text'] = () => ['(ai.qrText || "")', javascriptGenerator.ORDER_ATOMIC];

    Blockly.Blocks['ai_ocr_text'] = {
        init: function () {
            this.appendDummyInput().appendField("OCR Read Text");
            this.setOutput(true, "String");
            this.setColour('#7C3AED');
        }
    };
    pythonGenerator.forBlock['ai_ocr_text'] = () => ['""', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_ocr_text'] = () => ['(ai.ocrText || "")', javascriptGenerator.ORDER_ATOMIC];

    // --- VOICE BLOCKS ---
    Blockly.Blocks['ai_voice_command'] = {
        init: function () {
            this.appendDummyInput().appendField("Voice Command Text");
            this.setOutput(true, "String");
            this.setColour('#A855F7');
        }
    };
    pythonGenerator.forBlock['ai_voice_command'] = () => ['""', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_voice_command'] = () => ['(ai.voiceCommand || "")', javascriptGenerator.ORDER_ATOMIC];

    Blockly.Blocks['ai_voice_heard'] = {
        init: function () {
            this.appendDummyInput()
                .appendField("Voice Heard")
                .appendField(new Blockly.FieldTextInput("forward"), "WORD");
            this.setOutput(true, "Boolean");
            this.setColour('#A855F7');
        }
    };
    pythonGenerator.forBlock['ai_voice_heard'] = () => ['False', pythonGenerator.ORDER_ATOMIC];
    javascriptGenerator.forBlock['ai_voice_heard'] = (b) => {
        const w = (b.getFieldValue('WORD') || '').toLowerCase().replace(/'/g, "\\'");
        return [`(ai.voiceCommand || "").includes('${w}')`, javascriptGenerator.ORDER_FUNCTION_CALL];
    };

    Blockly.Blocks['ai_speak'] = {
        init: function () {
            this.appendValueInput("TEXT").appendField("Speak");
            this.setPreviousStatement(true, null);
            this.setNextStatement(true, null);
            this.setColour('#A855F7');
        }
    };
    pythonGenerator.forBlock['ai_speak'] = () => '';
    javascriptGenerator.forBlock['ai_speak'] = (b) => {
        const txt = javascriptGenerator.valueToCode(b, 'TEXT', javascriptGenerator.ORDER_NONE) || '""';
        return `speak(${txt});\n`;
    };

    // --- JAVASCRIPT GENERATORS FOR EXISTING HARDWARE & CONTROL BLOCKS ---
    javascriptGenerator.forBlock['robot_sketch'] = () => '';
    javascriptGenerator.forBlock['ten_number_100'] = (b) => [String(Number(b.getFieldValue('NUM') || 0)), javascriptGenerator.ORDER_ATOMIC];

    javascriptGenerator.forBlock['wait_seconds'] = (b) => {
        const s = javascriptGenerator.valueToCode(b, 'SECONDS', javascriptGenerator.ORDER_NONE) || '1';
        return `await _aiDelay((${s}) * 1000);\n`;
    };
    javascriptGenerator.forBlock['wait_ms'] = (b) => {
        const ms = javascriptGenerator.valueToCode(b, 'MS', javascriptGenerator.ORDER_NONE) || '100';
        return `await _aiDelay(${ms});\n`;
    };

    javascriptGenerator.forBlock['esp32_motor'] = (b) => {
        const m = b.getFieldValue('MOTOR');
        const dir = b.getFieldValue('DIR');
        const spd = javascriptGenerator.valueToCode(b, 'SPEED', javascriptGenerator.ORDER_NONE) || '80';
        if (dir === 'STOP') return `await robot.motor(${m}, 0);\n`;
        if (dir === 'BWD') return `await robot.motor(${m}, -(${spd}));\n`;
        return `await robot.motor(${m}, ${spd});\n`;
    };
    javascriptGenerator.forBlock['esp32_dual_motor'] = (b) => {
        const l = javascriptGenerator.valueToCode(b, 'LEFT_SPEED', javascriptGenerator.ORDER_NONE) || '80';
        const r = javascriptGenerator.valueToCode(b, 'RIGHT_SPEED', javascriptGenerator.ORDER_NONE) || '80';
        return `await robot.dualMotor(${l}, ${r});\n`;
    };
    javascriptGenerator.forBlock['esp32_stop_all_motors'] = () => `await robot.stopMotors();\n`;
    javascriptGenerator.forBlock['esp32_output'] = (b) => {
        const out = b.getFieldValue('OUT');
        const st = b.getFieldValue('STATE');
        const spd = javascriptGenerator.valueToCode(b, 'SPEED', javascriptGenerator.ORDER_NONE) || '100';
        return st === 'STOP' ? `await robot.output(${out}, 0);\n` : `await robot.output(${out}, ${spd});\n`;
    };
    javascriptGenerator.forBlock['esp32_servo'] = (b) => {
        const pin = b.getFieldValue('PIN');
        const ang = javascriptGenerator.valueToCode(b, 'ANGLE', javascriptGenerator.ORDER_NONE) || '90';
        return `await robot.servo(${pin}, ${ang});\n`;
    };
    javascriptGenerator.forBlock['esp32_servo_center'] = (b) => `await robot.servo(${b.getFieldValue('PIN')}, 90);\n`;

    javascriptGenerator.forBlock['esp32_ws2812_rgb'] = (b) => {
        const r = javascriptGenerator.valueToCode(b, 'R', javascriptGenerator.ORDER_NONE) || '0';
        const g = javascriptGenerator.valueToCode(b, 'G', javascriptGenerator.ORDER_NONE) || '0';
        const bVal = javascriptGenerator.valueToCode(b, 'B', javascriptGenerator.ORDER_NONE) || '0';
        return `await robot.rgb(${r}, ${g}, ${bVal});\n`;
    };
    javascriptGenerator.forBlock['esp32_ws2812_preset'] = (b) => `await robot.rgb(${b.getFieldValue('COLOR') || '0,0,0'});\n`;
    javascriptGenerator.forBlock['esp32_ws2812_off'] = () => `await robot.rgbOff();\n`;
    javascriptGenerator.forBlock['esp32_ws2812_blink'] = (b) => {
        const rgb = b.getFieldValue('COLOR') || '255,0,0';
        const times = b.getFieldValue('TIMES') || 3;
        const dly = b.getFieldValue('DELAY') || 250;
        return `for (let _i=0; _i<${times} && robot.isRunning(); _i++){ await robot.rgb(${rgb}); await _aiDelay(${dly}); await robot.rgbOff(); await _aiDelay(${dly}); }\n`;
    };

    javascriptGenerator.forBlock['esp32_digital_write'] = (b) => `await robot.digitalWrite(${b.getFieldValue('PIN')}, ${b.getFieldValue('STATE')});\n`;
    javascriptGenerator.forBlock['esp32_digital_read'] = (b) => [`(await robot.digitalRead(${b.getFieldValue('PIN')}))`, javascriptGenerator.ORDER_AWAIT];
    javascriptGenerator.forBlock['esp32_analog_read'] = (b) => [`(await robot.analogRead(${b.getFieldValue('PIN')}))`, javascriptGenerator.ORDER_AWAIT];
    javascriptGenerator.forBlock['esp32_sensor_read'] = (b) => [`(await robot.sensorRead(${b.getFieldValue('PORT')}))`, javascriptGenerator.ORDER_AWAIT];
    javascriptGenerator.forBlock['esp32_ultrasonic_read'] = (b) => [`(await robot.ultrasonicRead(${b.getFieldValue('TRIG')}, ${b.getFieldValue('ECHO')}))`, javascriptGenerator.ORDER_AWAIT];
    javascriptGenerator.forBlock['esp32_i2c_read'] = (b) => [`(await robot.i2cRead(${b.getFieldValue('ADDR')}, ${b.getFieldValue('REG')}, ${b.getFieldValue('NBYTES')}))`, javascriptGenerator.ORDER_AWAIT];
    javascriptGenerator.forBlock['esp32_i2c_write'] = (b) => {
        const val = javascriptGenerator.valueToCode(b, 'VALUE', javascriptGenerator.ORDER_NONE) || '0';
        return `await robot.i2cWrite(${b.getFieldValue('ADDR')}, ${b.getFieldValue('REG')}, ${val});\n`;
    };
    javascriptGenerator.forBlock['esp32_oled_print'] = (b) => {
        const txt = javascriptGenerator.valueToCode(b, 'TEXT', javascriptGenerator.ORDER_NONE) || '""';
        const line = javascriptGenerator.valueToCode(b, 'LINE', javascriptGenerator.ORDER_NONE) || '0';
        return `await robot.oledPrint(${line}, ${txt});\n`;
    };
    javascriptGenerator.forBlock['esp32_oled_clear'] = () => `await robot.oledClear();\n`;
    javascriptGenerator.forBlock['esp32_serial_print'] = (b) => {
        const txt = javascriptGenerator.valueToCode(b, 'TEXT', javascriptGenerator.ORDER_NONE) || '""';
        return `console.log('[AI]', ${txt});\n`;
    };
    javascriptGenerator.forBlock['esp32_serial_print_var'] = (b) => {
        const val = javascriptGenerator.valueToCode(b, 'VAL', javascriptGenerator.ORDER_NONE) || '0';
        return `console.log('[AI] ${b.getFieldValue('LABEL')}:', ${val});\n`;
    };
    javascriptGenerator.forBlock['esp32_map'] = (b) => {
        const v = javascriptGenerator.valueToCode(b, 'VAL', javascriptGenerator.ORDER_NONE) || '0';
        const fl = javascriptGenerator.valueToCode(b, 'FROM_LOW', javascriptGenerator.ORDER_NONE) || '0';
        const fh = javascriptGenerator.valueToCode(b, 'FROM_HIGH', javascriptGenerator.ORDER_NONE) || '100';
        const tl = javascriptGenerator.valueToCode(b, 'TO_LOW', javascriptGenerator.ORDER_NONE) || '0';
        const th = javascriptGenerator.valueToCode(b, 'TO_HIGH', javascriptGenerator.ORDER_NONE) || '180';
        return [`Math.round(((${v}) - (${fl})) * ((${th}) - (${tl})) / ((${fh}) - (${fl}) || 1) + (${tl}))`, javascriptGenerator.ORDER_ATOMIC];
    };

    // Stop-aware JS loops so browser never freezes
    javascriptGenerator.forBlock['controls_whileUntil'] = (block) => {
        const until = block.getFieldValue('MODE') === 'UNTIL';
        let cond = javascriptGenerator.valueToCode(block, 'BOOL', javascriptGenerator.ORDER_NONE) || 'false';
        if (until) cond = `!(${cond})`;
        let branch = javascriptGenerator.statementToCode(block, 'DO');
        return `while ((${cond}) && robot.isRunning()) {\n${branch}  await _aiDelay(15);\n}\n`;
    };
    javascriptGenerator.forBlock['controls_repeat_ext'] = (block) => {
        const times = javascriptGenerator.valueToCode(block, 'TIMES', javascriptGenerator.ORDER_NONE) || '0';
        const branch = javascriptGenerator.statementToCode(block, 'DO');
        return `for (let _c = 0; _c < (${times}) && robot.isRunning(); _c++) {\n${branch}  await _aiDelay(10);\n}\n`;
    };
};
