.pragma library
// Familles de fichiers (files-manage.js, viewer.js) et presse-papiers commun à tous les volets.
const FAMILLES = {
    image: "png jpg jpeg gif webp svg bmp ico avif heic tif tiff",
    code: "js mjs cjs ts tsx jsx py rb go rs c h cc cpp hpp java kt swift php sh bash zsh fish lua pl r sql css scss less html htm vue svelte dart cs",
    config: "json yaml yml toml ini cfg conf env xml lock service desktop gitignore editorconfig",
    text: "txt md markdown rst log csv tsv tex org adoc",
    archive: "zip tar gz tgz bz2 xz zst 7z rar deb rpm jar war iso",
    media: "mp3 wav ogg flac m4a opus mp4 mkv webm avi mov",
    doc: "pdf odt ods odp doc docx xls xlsx ppt pptx epub"
}
const BUREAU = "doc docx docm dot dotx odt ott rtf xls xlsx xlsm ods ots ppt pptx pps ppsx odp otp odg".split(" ")
const PAR_NOM = { makefile: "code", dockerfile: "code", license: "text", readme: "text", changelog: "text" }
const ICONES = { dir: "folder", image: "image", code: "file-code", config: "file-config", text: "file-text", archive: "archive", media: "media", doc: "file-doc", file: "file" }

function extension(nom) { const m = /\.([a-z0-9]+)$/i.exec(String(nom || "").split(/[?#]/)[0]); return m ? m[1].toLowerCase() : "" }
function famille(nom, dossier) {
    if (dossier) return "dir"
    const bas = String(nom).toLowerCase(), point = bas.lastIndexOf("."), e = point >= 0 ? bas.slice(point + 1) : ""
    for (const f in FAMILLES) if (e && FAMILLES[f].split(" ").indexOf(e) >= 0) return f
    return PAR_NOM[bas] || (point === 0 ? "config" : "file")
}
function icone(nom, dossier) { return ICONES[famille(nom, dossier)] }
// Ce que la visionneuse sait montrer : image, video, audio, pdf, office, text ou file.
function genre(nom) {
    const e = extension(nom)
    if (BUREAU.indexOf(e) >= 0) return "office"
    if (e === "pdf") return "pdf"
    if ("png jpg jpeg gif webp svg bmp ico avif".split(" ").indexOf(e) >= 0) return "image"
    if ("mp4 m4v webm mov".split(" ").indexOf(e) >= 0) return "video"
    if ("mp3 ogg oga opus wav m4a aac flac".split(" ").indexOf(e) >= 0) return "audio"
    return ["code", "config", "text"].indexOf(famille(String(nom).split("/").pop(), false)) >= 0 ? "text" : "file"
}
function markdown(nom) { return /\.(md|markdown)$/i.test(nom) }

var presse = null        // { machine, chemin, nom, mode: "copy" | "move" }
function copie() { return presse }
function retenir(x) { presse = x }
