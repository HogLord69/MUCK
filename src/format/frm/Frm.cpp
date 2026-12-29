#include "Frm.h"
#include "Direction.h"
#include "Frame.h"
#include "format/pal/Pal.h"

#include <algorithm>

namespace geck {

const std::vector<Direction>& Frm::directions() const {
    return _directions;
}

void Frm::setDirections(std::vector<Direction> directions) {
    _directions = std::move(directions);

    updateFrameDimensions();
}

uint32_t Frm::version() const {
    return _version;
}

void Frm::setVersion(const uint32_t& version) {
    _version = version;
}

uint16_t Frm::fps() const {
    return _fps;
}

void Frm::setFps(const uint16_t& fps) {
    _fps = fps;
}

uint16_t Frm::actionFrame() const {
    return _actionFrame;
}

void Frm::setActionFrame(const uint16_t& actionFrame) {
    _actionFrame = actionFrame;
}

uint16_t Frm::framesPerDirection() const {
    return _framesPerDirection;
}

void Frm::setFramesPerDirection(const uint16_t& framesPerDirection) {
    _framesPerDirection = framesPerDirection;
}

uint32_t Frm::width() const {
    size_t frames = 0;
    for (const Direction& direction : _directions) {
        frames = std::max(frames, direction.frames().size());
    }
    return static_cast<uint32_t>(_maxFrameWidth * frames);
}

uint32_t Frm::height() const {
    return static_cast<uint32_t>(_maxFrameHeight * _directions.size());
}

void Frm::updateFrameDimensions() {
    _maxFrameWidth = _directions.front().frames().front().width();
    _maxFrameHeight = _directions.front().frames().front().height();

    for (Direction& direction : _directions) {

        for (const Frame& frame : direction.frames()) {
            if (frame.width() > _maxFrameWidth)
                _maxFrameWidth = frame.width();
            if (frame.height() > _maxFrameHeight)
                _maxFrameHeight = frame.height();
        }
    }
}

Frm::Frm(const std::filesystem::path& path)
    : IFile(path) {
}

uint16_t Frm::maxFrameWidth() const {
    return _maxFrameWidth;
}

uint16_t Frm::maxFrameHeight() const {
    return _maxFrameHeight;
}

} // namespace geck
