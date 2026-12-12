#ifndef FOC_BARK_H
#define FOC_BARK_H

/*
   foc_bark.h - how often anyone floats a line. Each person's own timer
   (rw_bark.h, cl_life.h, dlg.py barks) asks foc_bark_ok first: nobody barks
   within FOC_BARK_GAP seconds of anybody else, so a crowd takes turns
   instead of talking over each other. The time of the last bark is an sfall
   global, shared by every script.

      if (foc_bark_ok) then begin
         float_msg(...);
         foc_bark_done;
      end
*/

#define FOC_BARK_LAST       "fc_barkt"  /* sfall global names are exactly 8 characters */
#define FOC_BARK_GAP        (60)        /* game seconds between any two barks */

#define foc_bark_ok         (((game_time - get_sfall_global_int(FOC_BARK_LAST)) >= FOC_BARK_GAP * ONE_GAME_SECOND) \
                             or (game_time < get_sfall_global_int(FOC_BARK_LAST)))
#define foc_bark_done       set_sfall_global(FOC_BARK_LAST, game_time)

#endif  // FOC_BARK_H
