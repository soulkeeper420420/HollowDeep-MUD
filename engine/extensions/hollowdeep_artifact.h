#ifndef HOLLOWDEEP_ARTIFACT_H
#define HOLLOWDEEP_ARTIFACT_H

#define HD_ARTIFACT_COUNT 3
#define HD_ARTIFACT_FILE "artifact-night.db"

int hd_artifact(creature *player, cmd *command);
int hd_artifact_kind(const object *item);
void hd_artifact_identify(creature *player, const object *item);
void hd_artifact_boss_defeated(creature *boss, creature *killer);
int hd_artifact_monster_hit(creature *victim, int damage);
int hd_artifact_award(creature *player, int kind);
int hd_artifact_reload(creature *player);
void hd_artifact_item(int kind, object *item);

#endif
