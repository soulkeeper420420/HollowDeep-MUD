#ifndef HD_PROFESSION_CAPACITY_NATIVE_H
#define HD_PROFESSION_CAPACITY_NATIVE_H
#include "../profession_capacity.h"
/* Private adapter: raw/native_used supplied by actual complete native
 * character-body validation on a protected offline copy. If the character
 * cannot be decoded, observe NULL once instead. Never guess the boundary by
 * scanning for trailer magic. No path, name, or save-writing API here. */
void hd_profession_capacity_native(hd_profession_capacity *,const unsigned char *raw,
                                   size_t raw_used,size_t native_used);
#endif
