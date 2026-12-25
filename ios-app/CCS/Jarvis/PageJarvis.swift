import Observation
import SwiftUI
import UIKit
import WebKit

/**
 * La page de Jarvis (voix, sessions, médias, comptes), gardée en vie d'un écran à l'autre : une
 * conversation ou une radio ne s'arrête pas quand on va lire un chat. Le micro n'est accordé qu'à
 * cette page ; les liens des cartes s'ouvrent hors de l'appli.
 */
@MainActor
@Observable
final class PageJarvis: NSObject {
    static let partage = PageJarvis()

    private(set) var vue: WKWebView? = nil
    private(set) var charge = false
    private(set) var erreur: String? = nil
    @ObservationIgnored private var adresse: URL? = nil
    @ObservationIgnored private var parlerAuChargement = false

    private override init() { super.init() }

    /// Charge la page si elle ne l'est pas déjà.
    func ouvrir(_ url: URL) {
        if vue != nil && adresse == url && erreur == nil { return }
        fermer()
        adresse = url
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .default()
        config.allowsInlineMediaPlayback = true
        config.mediaTypesRequiringUserActionForPlayback = []
        // le titre est déjà dans la barre de l'appli
        config.userContentController.addUserScript(WKUserScript(
            source: "document.documentElement.classList.add('integre')",
            injectionTime: .atDocumentEnd, forMainFrameOnly: true))
        let v = WKWebView(frame: .zero, configuration: config)
        v.navigationDelegate = self
        v.uiDelegate = self
        v.isOpaque = false
        v.backgroundColor = .systemBackground
        v.scrollView.keyboardDismissMode = .interactive
        vue = v
        v.load(URLRequest(url: url))
    }

    func recharger() {
        guard let v = vue, let u = adresse else { return }
        erreur = nil
        charge = false
        v.load(URLRequest(url: u))
    }

    /// Commence une conversation, tout de suite ou dès que la page est prête.
    func parler() {
        guard charge, let v = vue else {
            parlerAuChargement = true
            return
        }
        // sans effet si Jarvis écoute déjà, ou sur la page de connexion
        v.evaluateJavaScript(
            "if (['arret','veille','erreur'].includes(document.body.dataset.etat)) document.getElementById('orbe')?.click(); null",
            completionHandler: nil)
    }

    /// Déconnexion, ou autre adresse : la page, le micro et la radio s'arrêtent.
    func fermer() {
        vue?.stopLoading()
        vue?.navigationDelegate = nil
        vue?.uiDelegate = nil
        vue?.removeFromSuperview()
        vue = nil
        adresse = nil
        charge = false
        erreur = nil
    }

    private func echec(_ e: Error) {
        let n = e as NSError
        // navigation remplacée par une autre, ou refusée par nous : pas une panne
        if n.domain == NSURLErrorDomain && n.code == NSURLErrorCancelled { return }
        if n.domain == "WebKitErrorDomain" && n.code == 102 { return }
        erreur = n.localizedDescription
    }
}

extension PageJarvis: WKNavigationDelegate, WKUIDelegate {
    func webView(
        _ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction,
        decisionHandler: @escaping (WKNavigationActionPolicy) -> Void
    ) {
        // nouvelle fenêtre (targetFrame nul) : traitée par createWebViewWith
        guard let cadre = navigationAction.targetFrame, cadre.isMainFrame, let jarvis = adresse else {
            decisionHandler(.allow)
            return
        }
        let url = navigationAction.request.url
        if AdresseJarvis.dansLaPage(url, jarvis: jarvis) {
            decisionHandler(.allow)
        } else {
            decisionHandler(.cancel)
            ouvrirDehors(url)
        }
    }

    func webView(
        _ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
        for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures
    ) -> WKWebView? {
        ouvrirDehors(navigationAction.request.url)
        return nil
    }

    private func ouvrirDehors(_ url: URL?) {
        guard let u = url, u.scheme?.lowercased() == "https" else { return }
        UIApplication.shared.open(u)
    }

    func webView(
        _ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin,
        initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType,
        decisionHandler: @escaping (WKPermissionDecision) -> Void
    ) {
        let permis = type == .microphone && origin.`protocol` == "https" && origin.host == adresse?.host
        decisionHandler(permis ? .grant : .deny)
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        // la page de connexion de Portier n'est pas encore Jarvis
        guard webView.url?.host == adresse?.host else { return }
        erreur = nil
        charge = true
        if parlerAuChargement {
            parlerAuChargement = false
            parler()
        }
    }

    func webView(_ webView: WKWebView, didFail navigation: WKNavigation!, withError error: Error) { echec(error) }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        echec(error)
    }

    /// iOS a repris la mémoire de la page : on la recharge.
    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { recharger() }
}

/// Pose la page gardée en vie dans l'écran.
struct VuePageJarvis: UIViewRepresentable {
    let page: WKWebView

    func makeUIView(context: Context) -> UIView {
        let boite = UIView()
        poser(dans: boite)
        return boite
    }

    func updateUIView(_ boite: UIView, context: Context) {
        if page.superview !== boite { poser(dans: boite) }
    }

    private func poser(dans boite: UIView) {
        page.removeFromSuperview()
        page.frame = boite.bounds
        page.autoresizingMask = [.flexibleWidth, .flexibleHeight]
        boite.addSubview(page)
    }
}
