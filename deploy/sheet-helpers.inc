/* Keep lines within a standard 80-column terminal without requiring ANSI. */
static void hd_sheet_number(char *out, unsigned long n)
{
    char raw[32];
    size_t i, len;
    snprintf(raw, sizeof raw, "%lu", n);
    len = strlen(raw);
    for (i = 0; i < len; ++i) {
        if (i && (len - i) % 3 == 0) *out++ = ',';
        *out++ = raw[i];
    }
    *out = 0;
}

static void hd_sheet_meter(int fd, const char *label, int cur, int max, int color)
{
    char bar[17];
    int i, filled = max > 0 ? (int)(16L * MAX(0, MIN(cur, max)) / max) : 0;
    for (i = 0; i < 16; ++i) bar[i] = i < filled ? '#' : '.';
    bar[16] = 0;
    ANSI(fd, color);
    print(fd, "  %-13s [%s] %d/%d\n", label, bar, cur, max);
    ANSI(fd, WHITE);
}

static void hd_sheet_section(int fd, const char *label)
{
    ANSI(fd, CYAN);
    print(fd, "  == %s ==\n", label);
    ANSI(fd, WHITE);
}
