import QtQuick

// Appels liés à la vie d'un sous-onglet : la réponse qui arrive après sa fermeture est ignorée.
QtObject {
    property var vie: ({ fini: false })
    Component.onDestruction: vie.fini = true
    function appel(methode, params, suite) { const v = vie; Api.appel(methode, params, (r, e) => { if (!v.fini && suite) suite(r, e) }) }
    function http(methode, chemin, corps, suite) { const v = vie; Api.http(methode, chemin, corps, (r, e) => { if (!v.fini && suite) suite(r, e) }) }
}
