#pragma once

#include <filesystem>

namespace geck {

class Settings;

/**
 * The full download sets itself up: M.U.C.K. with every game's assets in one folder, the map workflow and its working copy
 * of Fallout 2 beside gecko.exe. The first time gecko is opened from such a folder (and again after the folder was moved, or
 * another one was opened) its settings are pointed at what is in it, so nobody is asked for a game.
 *
 * Such a folder says so itself: its assets bring workflow/config.full.json, which names the games beside it, and join() puts
 * those into workflow/config.json ("bundle": true), the one the tools read, keeping what the user has in it. A download of the
 * editor alone, a working copy somebody made themselves and a build inside a mod's project are left alone.
 */
namespace bundled_setup {

    /// The games that came with the full download put into the config the tools read, where it lacks them; a game the user set
    /// themselves stays as they set it. True when the config was written.
    bool joinConfig(const std::filesystem::path& workflow);

    /// The map workflow of the full download gecko.exe in @p applicationDir belongs to; empty when it is not one, or its
    /// Fallout 2 assets have not been unpacked.
    [[nodiscard]] std::filesystem::path workflowFolder(const std::filesystem::path& applicationDir);

    /// Point @p settings at the full download gecko.exe is in, unless it is already, or the user has changed them since.
    /// True when they were changed (the caller saves them).
    bool apply(Settings& settings, const std::filesystem::path& applicationDir);

} // namespace bundled_setup

} // namespace geck
