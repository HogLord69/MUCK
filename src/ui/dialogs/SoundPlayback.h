#pragma once

#include <QString>

namespace geck::sound {

/// A recording played as it is, by the system's own player (Windows' PlaySound; afplay, aplay elsewhere), starting
/// at once and returning. Not off screen, where the tests run.
void play(const QString& wav);
/// The recording playing now stopped.
void stop();

} // namespace geck::sound
