#ifndef FOC_WALK_H
#define FOC_WALK_H

/*
   foc_walk.h - people walking about their place, as Fallout 2's townsfolk do. Its own way (klamath/kcitizen.ssl and
   thirty more) is a timer and self_walk_to_tile(tile_num_in_direction(self_tile, random(0, 5), random(3, 7))): a few
   hexes off in one of the six directions, again and again. Here the same walk is kept to where the person belongs:

     home      where the map file stands them, remembered in a local var the first time they are seen. A walk goes to
               a hex within `range` of home, never further, so nobody drifts off across the map.
     in sight  only along a clear straight line from where they stand (obj_blocking_line): a wall, a counter, a shut
               door or another person in the way and they do not go. Nobody opens a door, leaves a room by the long
               way round, or comes out from behind a counter.
     no gaps   never to a hex with two opposite neighbours shut: a doorway, a passage one hex wide, the gap between
               two pieces of furniture. The player's way is never stood in. Home is the one exception: a keeper the
               map stands in a stall's mouth goes back to it.
     not now   nothing in combat, knocked down, mid-animation, or with the player within FOC_WALK_NEAR hexes and in
               sight, so someone the player walks up to stays to be talked to.

   A person with no hex to go to (behind a counter one hex deep) stands where they are.

   A script that uses it has a free local var for home (never var 0) and calls

      foc_walk_start                      from map_enter_p_proc, or critter_p_proc under a flag of its own
      foc_walk_handle(LVAR_HOME, range)   from timed_event_p_proc; range 0 keeps the person where they are

   tools/dlg.py writes both for a .dlg with `walk` lines. foc_home_tile(LVAR_HOME) is the person's own spot, for a
   script that tells people of one proto apart by where they stand (a dealer at the dice table, a keeper at a stall):
   use it in place of self_tile, which moves.
*/

#include "../sfall/sfall.h"

#define FOC_WALK_EVENT      (10)        /* fixed_param of the walk timer (dlg.py's barks use 9, cl_life.h 11 and 12) */
#define FOC_WALK_TRIES      (5)         /* hexes tried before giving this walk up */
#define FOC_WALK_NEAR       (3)         /* the player this near and in sight: stay to be talked to */
#define FOC_WALK_FAR        (8)         /* further than range + this from home, a scene has moved them: stay as put */
#ifndef FOC_WALK_MIN
#define FOC_WALK_MIN        (15)        /* seconds between walks, least and most */
#define FOC_WALK_MAX        (45)
#endif

procedure foc_walk_shut(variable t);
procedure foc_walk_spot(variable t);
procedure foc_walk_tick(variable lvar, variable range);

#define foc_home_tile(lvar)     (self_tile + ((local_var(lvar) - 1 - self_tile) * (local_var(lvar) != 0)))

#define foc_walk_start          flush_add_timer_event_sec(self_obj, random(4, FOC_WALK_MIN + 10), FOC_WALK_EVENT)

#define foc_walk_handle(lvar, range)                                                            \
   if (fixed_param == FOC_WALK_EVENT) then begin                                                \
      call foc_walk_tick(lvar, range);                                                          \
      flush_add_timer_event_sec(self_obj, random(FOC_WALK_MIN, FOC_WALK_MAX), FOC_WALK_EVENT);  \
   end

/* is this hex shut to a walker: a wall, a piece of furniture, a person? Their own hex is open to them */
procedure foc_walk_shut(variable t) begin
   if (t == self_tile) then
      return 0;
   if (obj_blocking_tile(t, self_elevation, BLOCKING_TYPE_BLOCK)) then
      return 1;
   return 0;
end

/* a hex to stop on: open, and not a gap (no two opposite neighbours shut) */
procedure foc_walk_spot(variable t) begin
   variable d := 0;
   if (foc_walk_shut(t)) then
      return 0;
   while (d < 3) do begin
      if (foc_walk_shut(tile_num_in_direction(t, d, 1))) then begin
         if (foc_walk_shut(tile_num_in_direction(t, d + 3, 1))) then
            return 0;
      end
      d += 1;
   end
   return 1;
end

procedure foc_walk_tick(variable lvar, variable range) begin
   variable home;
   variable t;
   variable ok;
   variable n := 0;
   home := local_var(lvar);
   if (home == 0) then begin
      home := self_tile + 1;
      set_local_var(lvar, home);
   end
   home -= 1;
   if (range <= 0) then
      return;
   if (combat_is_initialized or is_critter_dead(self_obj)) then
      return;
   if ((critter_state(self_obj) bwand (DAM_KNOCKED_DOWN bwor DAM_KNOCKED_OUT)) != 0) then
      return;
   if (anim_busy(self_obj)) then
      return;
   if (tile_distance_objs(self_obj, dude_obj) <= FOC_WALK_NEAR) then begin
      if (obj_can_see_obj(self_obj, dude_obj)) then
         return;
   end
   if (tile_distance(self_tile, home) > range + FOC_WALK_FAR) then
      return;
   while (n < FOC_WALK_TRIES) do begin
      n += 1;
      /* home itself one time in four, so a walk out is followed by a walk back */
      if (random(0, 3) == 0) then
         t := home;
      else begin
         t := tile_num_in_direction(home, random(0, 5), random(1, range));
         if (random(0, 1)) then
            t := tile_num_in_direction(t, random(0, 5), 1);
      end
      if ((t != self_tile) and (tile_distance(t, home) <= range)) then begin
         /* their own spot is always theirs to go back to, gap or not (a keeper in a stall's mouth) */
         if (t == home) then
            ok := (foc_walk_shut(t) == 0);
         else
            ok := foc_walk_spot(t);
         if (ok) then begin
            if (obj_blocking_line(self_obj, t, BLOCKING_TYPE_BLOCK) == 0) then begin
               animate_move_obj_to_tile(self_obj, t, ANIMATE_WALK);
               return;
            end
         end
      end
   end
end

#endif  // FOC_WALK_H
