#pragma once
#include <Arduino.h>
constexpr uint8_t LED_PIN=4, BUZZER_PIN=5, BUTTON_PIN=6, DHT_PIN=3;
constexpr unsigned long BAUD=115200, COMM_TIMEOUT_MS=3000;
constexpr size_t RX_SIZE=320;
enum Device : uint8_t { LED_DEV, BUZZER_DEV, OLED_DEV, DHT_DEV, BMP_DEV, ADC_DEV, BTN_DEV, ACC_DEV, UNKNOWN };
using Flash = const __FlashStringHelper*;
