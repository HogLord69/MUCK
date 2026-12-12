/*
   foc_crit.h - what the mod's people do when the player kills, hurts or robs
   them, the way Fallout 1 and 2, Sonora and Nevada script theirs: about nine
   in ten of their people do all of this (tools/script_survey.py).

   KILLED, in destroy_p_proc. Only a death at the player's hand counts: the
   player is source_obj and the critter is dead (destroy_object on a living
   critter, someone walking off the map, runs destroy_p_proc too).
     foc_killed_good      townsfolk, traders, guards, settlers: Fallout 2's
                          inc_good_critter (reppoint.h), 10 karma lost and a
                          good kill counted; a child costs 15 more and makes
                          the player a childkiller
     foc_killed_evil      raiders, slavers, Thorne's forces: inc_evil_critter,
                          5 karma and a bad kill
     foc_killed_neutral   inc_neutral_critter: no karma, but a child counts
     (animals, ferals and machines change nothing, as Fallout 2's animals)
     foc_killed(kind)     the same, by FOC_GOOD, FOC_EVIL, FOC_NEUTRAL or
                          FOC_BEAST worked out when they die (foccrit.ssl)

   A GRUDGE, held in a local variable of the script's own (lv):
     foc_hurt(lv)         damage_p_proc: the player hurt them
     foc_caught(lv)       pickup_p_proc: caught picking their pocket. The
                          first time they say so (foccrit.msg); the second,
                          a grudge and a fight, as focsteal.ssl does for
                          their things. Looting their body runs pickup_p_proc
                          too, and counts for nothing here.
     foc_grudge(lv)       critter_p_proc: with a grudge, they go for the
                          player on sight (Fallout 2's LVAR_Hostile)
     foc_grudged(lv)      talk_p_proc: true while they hold one; they fight
                          instead of talking
   Party members hold no grudge.

   Each of these is a whole statement: write it on its own, with no ';'
   after it. Include after command.h (reppoint.h comes with it).
*/

#ifndef FOC_CRIT_H
#define FOC_CRIT_H

#define FOC_BEAST           (0)
#define FOC_GOOD            (1)
#define FOC_EVIL            (2)
#define FOC_NEUTRAL         (3)

/* the grudge variable's values: numbers no older use of the same local
   variable in a saved game would have left in it */
#define FOC_WARNED          (4701)
#define FOC_GRUDGE          (4702)

#define foc_in_party(x)         (party_member_obj(obj_pid(x)) != 0)
/* no script, or only foccrit.ssl's, which a script of their own replaces
   (gl_foc.ssl gives it to the critters left without one) */
#define foc_unscripted(x)       ((get_script(x) == 0) or (get_script(x) == SCRIPT_FOCCRIT))
#define foc_dead_by_player      ((source_obj == dude_obj) and is_critter_dead(self_obj))

/* The pickpocket lines foc_caught floats: foccrit.msg's. A mod with no foccrit has dlg.py put them in each
   script's own .msg and define these four before including this header. */
#ifndef FOC_CAUGHT_MSG
#define FOC_CAUGHT_MSG          SCRIPT_FOCCRIT
#define FOC_CAUGHT_WARN         200             /* the first warning ... */
#define FOC_CAUGHT_WARN_LAST    204             /* ... to the last, one picked at random */
#define FOC_CAUGHT_AGAIN        210             /* caught a second time */
#endif

#define foc_killed_good         if (foc_dead_by_player) then begin inc_good_critter end
#define foc_killed_evil         if (foc_dead_by_player) then begin inc_evil_critter end
#define foc_killed_neutral      if (foc_dead_by_player) then begin inc_neutral_critter end
#define foc_killed(kind)        if (foc_dead_by_player) then begin                  \
                                   if ((kind) == FOC_GOOD) then begin               \
                                      inc_good_critter                              \
                                   end                                              \
                                   else if ((kind) == FOC_EVIL) then begin          \
                                      inc_evil_critter                              \
                                   end                                              \
                                   else if ((kind) == FOC_NEUTRAL) then begin       \
                                      inc_neutral_critter                           \
                                   end                                              \
                                end

#define foc_hurt(lv)            if ((source_obj == dude_obj) and not foc_in_party(self_obj)) then begin \
                                   set_local_var(lv, FOC_GRUDGE);                                    \
                                end

#define foc_caught(lv)          if ((source_obj == dude_obj) and not (is_critter_dead(self_obj)       \
                                    or foc_in_party(self_obj))) then begin                            \
                                   if (local_var(lv) == FOC_WARNED) then begin                        \
                                      set_local_var(lv, FOC_GRUDGE);                                  \
                                      float_msg(self_obj, message_str(FOC_CAUGHT_MSG, FOC_CAUGHT_AGAIN), FLOAT_MSG_RED); \
                                      attack(dude_obj);                                               \
                                   end                                                                \
                                   else if (local_var(lv) != FOC_GRUDGE) then begin                   \
                                      set_local_var(lv, FOC_WARNED);                                  \
                                      float_msg(self_obj, message_str(FOC_CAUGHT_MSG, random(FOC_CAUGHT_WARN, FOC_CAUGHT_WARN_LAST)), FLOAT_MSG_RED); \
                                   end                                                                \
                                end

#define foc_grudged(lv)         (local_var(lv) == FOC_GRUDGE)

#define foc_grudge(lv)          if (foc_grudged(lv) and not (combat_is_initialized or is_critter_dead(self_obj) \
                                    or is_critter_dead(dude_obj) or foc_in_party(self_obj))) then begin           \
                                   if (obj_can_see_obj(self_obj, dude_obj)) then                                  \
                                      attack(dude_obj);                                                           \
                                end

#endif
