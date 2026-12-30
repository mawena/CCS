import QtQuick
import QtQuick.Shapes
Shape {
    id: a
    property real part: 0
    property color couleur: Theme.succes
    property int taille: 22
    property int epais: 3
    width: taille; height: taille; layer.enabled: true; layer.samples: 4
    ShapePath { strokeColor: Theme.traitFort; strokeWidth: a.epais; fillColor: "transparent"; PathAngleArc { centerX: a.taille / 2; centerY: a.taille / 2; radiusX: (a.taille - a.epais) / 2; radiusY: radiusX; startAngle: 0; sweepAngle: 360 } }
    ShapePath { strokeColor: a.couleur; strokeWidth: a.epais; fillColor: "transparent"; capStyle: ShapePath.RoundCap; PathAngleArc { centerX: a.taille / 2; centerY: a.taille / 2; radiusX: (a.taille - a.epais) / 2; radiusY: radiusX; startAngle: -90; sweepAngle: Math.max(0.01, Math.min(1, a.part)) * 360 } }
}
