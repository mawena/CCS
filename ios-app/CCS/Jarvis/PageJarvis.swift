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
    /// La page servie ne sait pas recevoir la session d'un chat (Jarvis pas à jour).
    private(set) var sansContexte = false
    /// Session du chat d'où l'on parle (feuille ouverte depuis un chat), ou nil.
    @ObservationIgnored private(set) var session: SessionJarvis? = nil
    @ObservationIgnored private var parlerDeLaSession = false
    @ObservationIgnored private var adresse: URL? = nil
    @ObservationIgnored private var parlerAuChargement = false

    private override init() { super.init() }

    /// Charge la page si elle ne l'est pas déjà.
    func ouvrir(_ url: URL) {
        if vue != nil && adresse == url && erreur == nil { return }
        detruire()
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

    /// Bouton d'un chat : Jarvis, au courant de cette session, écoute dès que la page est à l'écran.
    func parlerDe(_ s: SessionJarvis) {
        session = s
        parlerDeLaSession = true
        parlerAuChargement = false
    }

    /// La page vient d'être posée à l'écran : le micro ne s'ouvre que pour une page visible.
    func affichee() {
        if charge && parlerDeLaSession { transmettre(parler: true) }
    }

    /// Feuille du chat fermée : la conversation s'arrête, le contexte avec elle.
    func quitterSession() {
        guard session != nil else { return }
        session = nil
        parlerDeLaSession = false
        sansContexte = false
        if charge { transmettre(parler: false) }
    }

    private func transmettre(parler: Bool?) {
        guard let v = vue else { return }
        if parler == true { parlerDeLaSession = false }
        v.callAsyncJavaScript(
            "if (typeof window.jarvisContexte !== 'function') return false; window.jarvisContexte(d); return true",
            arguments: ["d": SessionJarvis.demande(session, parler: parler)], in: nil, in: .page
        ) { [weak self] r in
            guard let s = self, s.session != nil else { return }
            var recu = false
            if case .success(let valeur) = r { recu = (valeur as? Bool) == true }
            s.sansContexte = !recu
            // Jarvis pas à jour : il écoute quand même, sans savoir de quelle session on parle
            if !recu && parler == true { s.parler() }
        }
    }

    /// Déconnexion : la page, le micro et la radio s'arrêtent.
    func fermer() {
        session = nil
        parlerDeLaSession = false
        parlerAuChargement = false
        detruire()
    }

    /// Autre adresse, ou page en panne : la page est refaite, la session du chat est gardée.
    private func detruire() {
        vue?.stopLoading()
        vue?.navigationDelegate = nil
        vue?.uiDelegate = nil
        vue?.removeFromSuperview()
        vue = nil
        adresse = nil
        charge = false
        erreur = nil
        sansContexte = false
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
        if session != nil {
            transmettre(parler: parlerDeLaSession ? true : nil)
        } else if parlerAuChargement {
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

    func makeUIView(context: Context) -> BoiteJarvis {
        let boite = BoiteJarvis()
        boite.page = page
        return boite
    }

    func updateUIView(_ boite: BoiteJarvis, context: Context) {
        boite.page = page
        boite.poser()
    }
}

/**
 * La page est unique, mais deux écrans peuvent la montrer (Plus → Jarvis, feuille d'un chat) :
 * seul celui qui est à l'écran la prend.
 */
final class BoiteJarvis: UIView {
    var page: WKWebView? = nil

    func poser() {
        guard let p = page, window != nil, p.superview !== self else { return }
        p.removeFromSuperview()
        p.frame = bounds
        addSubview(p)
        PageJarvis.partage.affichee()
    }

    override func didMoveToWindow() {
        super.didMoveToWindow()
        poser()
    }

    override func layoutSubviews() {
        super.layoutSubviews()
        if let p = page, p.superview === self { p.frame = bounds }
    }
}
