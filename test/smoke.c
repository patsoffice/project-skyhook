/* Skyhook 68010 smoke test — freestanding, no libc, no headers.
 * Copyright (C) 2026 Patrick Lawrence.
 * SPDX-License-Identifier: GPL-2.0-or-later */
int main(void)
{
    volatile int x = 42;
    return (int)x;
}
