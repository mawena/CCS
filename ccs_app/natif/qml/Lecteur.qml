import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import QtMultimedia

// Lecteur natif d'un son ou d'une vidéo.
Item {
    id: t
    property bool video: false
    property string titre: ""
    property alias source: p.source
    property bool lance: true
    function temps(ms) { const s = Math.floor(ms / 1000); return Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0") }
    implicitHeight: video ? Math.min(420, ecran.sourceRect.height > 0 ? width * ecran.sourceRect.height / ecran.sourceRect.width : 300) + 52 : 60
    MediaPlayer { id: p; audioOutput: AudioOutput { id: son; volume: 1 } videoOutput: ecran; onSourceChanged: if (source != "" && t.lance) play() }
    Component.onDestruction: p.stop()
    VideoOutput { id: ecran; visible: t.video; anchors { left: parent.left; right: parent.right; top: parent.top; bottom: barre.top } TapHandler { onTapped: p.playbackState === MediaPlayer.PlayingState ? p.pause() : p.play() } }
    RowLayout {
        id: barre
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 10; rightMargin: 14 } height: t.video ? 52 : 60; spacing: 10
        Bouton { implicitWidth: 36; implicitHeight: 36; petit: true; genre: "primaire"; icone: p.playbackState === MediaPlayer.PlayingState ? "pause" : "play"; bulle: p.playbackState === MediaPlayer.PlayingState ? "Pause" : "Lire"; onClicked: p.playbackState === MediaPlayer.PlayingState ? p.pause() : p.play() }
        Texte { text: p.error !== MediaPlayer.NoError ? "Lecture impossible : " + p.errorString : t.temps(p.position) + " / " + t.temps(p.duration); font.pixelSize: 12; color: p.error !== MediaPlayer.NoError ? Theme.erreur : Theme.encre2; Layout.fillWidth: p.error !== MediaPlayer.NoError }
        Slider { visible: p.error === MediaPlayer.NoError; Layout.fillWidth: true; from: 0; to: Math.max(1, p.duration); value: p.position; onMoved: p.position = value
            background: Rectangle { x: parent.leftPadding; y: parent.height / 2 - 2; width: parent.availableWidth; height: 4; radius: 2; color: Theme.trait; Rectangle { height: 4; radius: 2; color: Theme.encre; width: parent.width * p.position / Math.max(1, p.duration) } }
            handle: Rectangle { x: parent.leftPadding + parent.visualPosition * (parent.availableWidth - width); y: parent.height / 2 - 6; width: 12; height: 12; radius: 6; color: Theme.encre } }
        Bouton { petit: true; genre: "plat"; icone: son.muted ? "volume-x" : "volume-2"; bulle: son.muted ? "Remettre le son" : "Couper le son"; onClicked: son.muted = !son.muted }
    }
}
