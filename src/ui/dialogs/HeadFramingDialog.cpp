#include "HeadFramingDialog.h"

#include "ui/assets/ModToolsRunner.h"
#include "ui/dialogs/HeadFramingWidget.h"
#include "ui/theme/ThemeManager.h"

#include <QDialogButtonBox>
#include <QJsonObject>
#include <QLabel>
#include <QPointer>
#include <QPushButton>
#include <QVBoxLayout>

namespace geck {

using namespace ui::constants;

HeadFramingDialog::HeadFramingDialog(ModToolsRunner* runner, const QString& head, const QImage& screen,
    const QImage& backdrop, QWidget* parent)
    : QDialog(parent)
    , _runner(runner)
    , _head(head) {
    setWindowTitle(QString("Size and Place: %1").arg(head));
    setModal(true);
    auto* main = new QVBoxLayout(this);
    main->setContentsMargins(SPACING_LOOSE, SPACING_LOOSE, SPACING_LOOSE, SPACING_LOOSE);
    main->setSpacing(SPACING_LOOSE);
    _framing = new HeadFramingWidget();
    _framing->setScreen(screen);
    _framing->setBackdrop(backdrop);
    _framing->setBackdrops({ { 0, "the conversation's" } }, 0);
    main->addWidget(_framing);
    _infoLabel = new QLabel();
    _infoLabel->setObjectName("framingInfo");
    _infoLabel->setWordWrap(true);
    main->addWidget(_infoLabel);
    auto* buttons = new QDialogButtonBox(QDialogButtonBox::Close);
    _closeButton = buttons->button(QDialogButtonBox::Close);
    _renderButton = buttons->addButton("Render It So", QDialogButtonBox::ActionRole);
    _renderButton->setObjectName("renderHeadButton");
    _renderButton->setToolTip("Render the head's 16 files again at this size (about two and a half minutes) and put them in "
                              "place of the mod's. The old ones are kept.");
    main->addWidget(buttons);
    connect(buttons, &QDialogButtonBox::rejected, this, &HeadFramingDialog::reject);
    connect(_renderButton, &QPushButton::clicked, this, &HeadFramingDialog::render);
    connect(_framing, &HeadFramingWidget::framingChanged, this, &HeadFramingDialog::updateButtons);
    setInfo("Finding the model the head was made from...");
    updateButtons();
    // closed before the answer: the runner is the editor's, and outlives this window
    _runner->run({ "head-open", "--name", _head }, [self = QPointer<HeadFramingDialog>(this)](const ModToolResult& result) {
        if (self) {
            self->showOpened(result);
        }
    });
}

void HeadFramingDialog::setInfo(const QString& text, bool error) {
    _infoLabel->setStyleSheet(error ? ui::theme::styles::statusError() : ui::theme::styles::statusInfo());
    _infoLabel->setText(text);
}

void HeadFramingDialog::updateButtons() {
    _framing->setEnabled(!_busy);
    _closeButton->setEnabled(!_busy || !_framing->hasStill());
    _renderButton->setEnabled(!_busy && _framing->hasStill() && _framing->framing().text() != _madeAs);
}

void HeadFramingDialog::showOpened(const ModToolResult& result) {
    _busy = false;
    if (!result.ok) {
        setInfo(result.error, true);
        updateButtons();
        return;
    }
    const QJsonObject still = result.json.value("still").toObject();
    _framing->setStill(QImage(still.value("png").toString()), still);
    HeadFraming now;
    if (!HeadFraming::read(result.json.value("framing").toObject(), now)) {
        now = HeadFraming(); // rendered before a size could be chosen: at Fallout 2's own heads'
    }
    _framing->setFraming(now);
    _madeAs = now.text();
    setInfo("Drag the head to move it, turn the wheel to size it. Where the model was cut off and it shows, it is red; "
            "Fit hides it. Render It So makes the head's files again at this size.");
    updateButtons();
}

void HeadFramingDialog::render() {
    if (_busy || !_framing->hasStill()) {
        return;
    }
    _busy = true;
    const QString as = _framing->framing().text();
    setInfo("Rendering every frame of the head at this size, about two and a half minutes...");
    updateButtons();
    _runner->run({ "head-resize", "--name", _head, "--framing=" + as }, [this, as](const ModToolResult& result) {
        _busy = false;
        if (!result.ok) {
            setInfo("Not rendered: the head is as it was.\n" + result.error, true);
            updateButtons();
            return;
        }
        _madeAs = as;
        _rendered = true;
        const QJsonObject still = result.json.value("still").toObject();
        if (const QImage picture(still.value("png").toString()); !picture.isNull()) {
            _framing->setStill(picture, still);
        }
        _infoLabel->setStyleSheet(ui::theme::styles::statusSuccess());
        _infoLabel->setText(QString("%1 is rendered at this size in your mod. Tools > Apply New Art puts it in the game.").arg(_head));
        updateButtons();
        emit headRendered();
    });
}

void HeadFramingDialog::reject() {
    if (_busy && _framing->hasStill()) {
        return; // the render is writing the head's files
    }
    QDialog::reject();
}

} // namespace geck
