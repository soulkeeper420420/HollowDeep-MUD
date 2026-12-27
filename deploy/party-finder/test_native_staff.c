/* Test the actual transformed staff reader in a disposable working directory.
 * Unreferenced native staff commands are removed by linker section GC. */
#include "mstruct.h"
#include "native_bridge.h"
#include "native_spy.h"
#include "hollowdeep_staff.h"
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static unsigned int checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr, "FAILED %d: %s\n", __LINE__, #x); return 1; } } while (0)
long hd_staff_test_now(void) { return 1800000000L; }
static int write_state(const char *text)
{
    FILE *f = fopen("hollowdeep-data/staff.db", "w");
    if (!f) return 0;
    if (fputs(text, f) < 0) { fclose(f); return 0; }
    return fclose(f) == 0;
}
int main(void)
{
    creature p, a;
    struct stat st;
    memset(&p, 0, sizeof(p));
    strcpy(p.name, "Finderhero"); p.type = PLAYER; p.fd = 1;
    CHECK(!hd_staff_party_finder_eligible(&p));
    CHECK(lstat("hollowdeep-data", &st) < 0); /* Finder never creates missing directory */
    CHECK(hd_staff_role(&p) == HD_ROLE_PLAYER); /* legacy loader still creates it */
    CHECK(!lstat("hollowdeep-data", &st) && S_ISDIR(st.st_mode));
    CHECK(hd_staff_party_finder_eligible(&p));
    CHECK(lstat("hollowdeep-data/staff.db", &st) < 0); /* no empty ledger write */
    CHECK(write_state("HOLLOWDEEP_STAFF 1 1 0\nFinderhero 0 1800000060\n"));
    CHECK(!hd_staff_party_finder_eligible(&p));
    CHECK(write_state("HOLLOWDEEP_STAFF 1 1 0\nFinderhero 0 1799999999\n"));
    CHECK(hd_staff_party_finder_eligible(&p)); /* expired mute */
    CHECK(write_state("HOLLOWDEEP_STAFF 1 1 0\nFinderhero 1 0\n"));
    CHECK(!hd_staff_party_finder_eligible(&p));
    CHECK(write_state("HOLLOWDEEP_STAFF 1 0 0\n"));
    CHECK(hd_staff_party_finder_eligible(&p));
    memset(&a, 0, sizeof a); strcpy(a.name, "Adminhero"); a.type = PLAYER; a.fd = 2;
    CHECK(!hd_staff_spy_pair(&a,&p));
    CHECK(write_state("HOLLOWDEEP_STAFF 1 1 0\nAdminhero 2 0\n"));
    CHECK(hd_staff_spy_pair(&a,&p));
    CHECK(!hd_staff_spy_pair(&a,&a));
    p.class = CARETAKER; CHECK(!hd_staff_spy_pair(&a,&p)); p.class = 0;
    CHECK(write_state("HOLLOWDEEP_STAFF 1 2 0\nAdminhero 2 0\nFinderhero 1 0\n"));
    CHECK(!hd_staff_spy_pair(&a,&p));
    CHECK(write_state("HOLLOWDEEP_STAFF 1 1 0\nAdminhero 1 0\n"));
    CHECK(!hd_staff_spy_pair(&a,&p));
    CHECK(write_state("invalid ledger\n"));
    CHECK(!hd_staff_spy_pair(&a,&p));
    CHECK(!hd_staff_party_finder_eligible(&p));
    CHECK(write_state("HOLLOWDEEP_STAFF 1 0 0\n"));
    CHECK(!chmod("hollowdeep-data/staff.db", 0666));
    CHECK(!hd_staff_party_finder_eligible(&p));
    CHECK(!unlink("hollowdeep-data/staff.db"));
    CHECK(!symlink("/dev/null", "hollowdeep-data/staff.db"));
    CHECK(!hd_staff_party_finder_eligible(&p));
    CHECK(!unlink("hollowdeep-data/staff.db"));
    CHECK(!rmdir("hollowdeep-data"));
    CHECK(!symlink("/tmp", "hollowdeep-data"));
    CHECK(!hd_staff_party_finder_eligible(&p));
    CHECK(!unlink("hollowdeep-data"));
    printf("Native Finder staff eligibility: %u checks passed\n", checks);
    return 0;
}
