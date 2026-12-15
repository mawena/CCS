"use strict";
const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("ccsBureau", {
  plateforme: "windows",
  serveur: () => ipcRenderer.invoke("serveur:lire"),
  changerServeur: (url) => ipcRenderer.invoke("serveur:changer", url),
  reessayer: () => ipcRenderer.invoke("serveur:reessayer"),
});
