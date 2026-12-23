#pragma once
#include "Config.h"
void pollSerial();
void prefix(Flash kind, uint16_t id, const char* name);
void errorReply(uint16_t id, Flash reason);
