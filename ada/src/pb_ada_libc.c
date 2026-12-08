/* Symbols the light-stm32f4 runtime does not pull in from libc.
 * pb_decode compares errmsg strings. memcpy and memset come from libgnat.
 * This file is linked only by the STM32F4 crate (the host crate has libc).
 */
int strcmp(const char *a, const char *b)
{
    while (*a != '\0' && *a == *b) {
        a++;
        b++;
    }
    return (int)((unsigned char)*a) - (int)((unsigned char)*b);
}
