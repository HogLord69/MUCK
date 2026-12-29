#pragma once

namespace geck {

/// Opens the graphics connection every texture in the program shares, on the calling thread, and keeps it open for
/// as long as the program runs. Call it on the main thread before any thread that draws is started.
///
/// SFML makes that connection when the first texture is made, on whichever thread makes it, and hangs it on a hidden
/// window. Windows destroys a thread's windows when the thread ends. A thumbnail thread that drew before any map was
/// open therefore took the connection with it when it was done: the map went black and the program crashed.
void openGraphicsConnection();

} // namespace geck
