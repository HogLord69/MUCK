#ifndef FOC_DLG_H
#define FOC_DLG_H

#include "foc_shop.h"

/*
   foc_dlg.h - shorthands for the conditions and actions written in
   mod/dialog_src/*.dlg (tools/dlg.py compiles those into .ssl + .msg).

   Conditions in a .dlg are plain SSL expressions; these keep them short:

     skill(SKILL_SPEECH) >= 60        the player's skill
     stat(STAT_iq) <= 3               the player's stat
     has(PID_ROPE)                    the player carries at least one
     gv(GVAR_FOC_X) == 2              a global
     lv(LVAR_MET)                     this critter's local (dlg `lvar` names)
     male / female                    the player's sex

   Remember sslc's `and` / `or` evaluate both sides.
*/

#define skill(s)        has_skill(dude_obj, s)
#define stat(s)         get_critter_stat(dude_obj, s)
#define has(p)          (dude_item_count(p) > 0)
#define count(p)        dude_item_count(p)
#define gv(x)           global_var(x)
#define lv(x)           local_var(x)
#define male            (dude_is_male)
#define female          (dude_is_female)

/* gv/lv setters used in `do { }` blocks */
#define setg(x, v)      set_global_var(x, v)
#define setl(x, v)      set_local_var(x, v)

/* Statement helpers for `do { }` blocks, each a single call so they are safe
   after a bare `if ... then`:  give(PID_ROPE, 1); take(PID_ROPE, 1); xp(100);
   caps(50); (negative caps takes them). Include after command.h. */
procedure dlg_give(variable p, variable n);
procedure dlg_take(variable p, variable n);
procedure dlg_xp(variable n);

#define give(p, n)      call dlg_give(p, n)
#define take(p, n)      call dlg_take(p, n)
#define xp(n)           call dlg_xp(n)
#define caps(n)         item_caps_adjust(dude_obj, n)

procedure dlg_give(variable p, variable n) begin
   give_pid_qty(dude_obj, p, n)
end

procedure dlg_take(variable p, variable n) begin
   remove_pid_qty(dude_obj, p, n)
end

procedure dlg_xp(variable n) begin
   give_xp(n);
end

#endif  // FOC_DLG_H
