// Lecteur PCM 16 bits : petite réserve pour absorber les à-coups du réseau, sans laisser le retard grandir.
class Lecteur extends AudioWorkletProcessor {
  constructor({ processorOptions }) {
    super();
    this.voies = processorOptions.voies;
    this.anneau = new Float32Array(sampleRate * this.voies); // une seconde
    this.lu = this.ecrit = 0; // en échantillons, toutes voies confondues
    this.joue = false;
    this.port.onmessage = ({ data }) => {
      const s = new Int16Array(data);
      for (let i = 0; i < s.length; i += 1) this.anneau[(this.ecrit + i) % this.anneau.length] = s[i] / 32768;
      this.ecrit += s.length;
      const cible = Math.round(sampleRate * .1) * this.voies;
      if (this.ecrit - this.lu > cible * 4) this.lu = this.ecrit - cible;
      if (this.ecrit - this.lu >= cible) this.joue = true;
    };
  }

  process(_, [sortie]) {
    const n = sortie[0].length;
    if (this.joue && this.ecrit - this.lu >= n * this.voies) {
      for (let i = 0; i < n; i += 1) {
        for (let v = 0; v < sortie.length; v += 1) {
          sortie[v][i] = this.anneau[(this.lu + i * this.voies + (v % this.voies)) % this.anneau.length];
        }
      }
      this.lu += n * this.voies;
    } else {
      this.joue = false; // réserve vide : attendre qu'elle se remplisse
    }
    return true;
  }
}
registerProcessor('lecteur', Lecteur);
