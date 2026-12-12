/*
   foc_shop.h - what trading costs in the mod. A conversation's `barter` trades at FOC_MARKUP percent over the
   engine's own price (gdialog_set_barter_mod; a negative figure is cheaper for the player), and dlg.py sets it as
   every talk opens, for the dialogue window's Barter button. 0 is Fallout 2's own prices: raise it to make
   trading harder. A .dlg's barter_mod line sets one trader's own.
*/

#ifndef FOC_SHOP_H
#define FOC_SHOP_H

#define FOC_MARKUP          (0)         /* percent, the argument of gdialog_set_barter_mod */
#define FOC_MARKUP_FRIEND   (0)         /* what somebody who vouches for the player asks */

#endif
