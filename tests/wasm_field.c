// Test-only access to the exact SIMD arithmetic used by walk.c.
#include "../web/field.h"
static F xy[2];
F *inputs(void) { return xy; }
void multiply(void) { mul(&xy[0], &xy[0], &xy[1]); }
