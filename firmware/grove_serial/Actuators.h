#pragma once
#include "Config.h"
extern bool ledOn;
extern uint16_t frequency;
void beginOutputs();
void clearOutputs();
void resetOutputs(Flash status);
Flash setOutput(Device dev, char* value);
void printOutput(Device dev);
