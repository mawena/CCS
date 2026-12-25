"""Masquage des secrets (journal des actions, recherche) : rien de sensible ne doit passer."""

import shlex
import unittest

from ccs_app import redact

S = "Zq9!secretXYZ"          # le secret à ne jamais retrouver


class MaskTest(unittest.TestCase):
    def assertHidden(self, text, secret=S):
        out = redact.mask(text)
        self.assertNotIn(secret, out, f"{text!r} → {out!r}")
        self.assertIn("***", out)

    def test_assignments_and_options(self):
        for text in (f"mysql --password={S} -h db", f"tool --password {S}", f"tool --token={S}",
                     f"tool --api-key {S}", f"tool --client-secret '{S}'", f"TOKEN={S} ./run",
                     f"export GITHUB_TOKEN='{S}'", f"env MYSQL_PWD={S} mysqldump base",
                     f'PASSWORD="deux mots {S}" make', f"app --passphrase {S}", f"app key={S}",
                     f"OPENAI_API_KEY={S}", f'{{"password": "{S}"}}', f"password: {S}",
                     f"mot_de_passe={S}", f"docker run -e DB_PASSWORD={S} img",
                     f"openssl enc -pass pass:{S}", f"gpg --passphrase={S}"):
            with self.subTest(text=text):
                self.assertHidden(text)

    def test_short_options(self):
        for text in (f"mysql -uroot -p{S} base", f"sshpass -p {S} ssh u@h", f"sshpass -p'{S}' ssh h",
                     f"sshpass -p simple ssh h", f"docker login -u moi -p {S}", f"7z x -p{S} a.7z",
                     f"redis-cli -a {S} ping", f"outil -p{S}", "outil -pabc123simple", f"curl -u admin:{S} https://x",
                     f"curl --user admin:{S} https://x"):
            with self.subTest(text=text):
                self.assertHidden(text, "simple" if "simple" in text else S)

    def test_urls_and_headers(self):
        for text in (f"git clone https://moi:{S}@github.com/a/b", "curl https://ghp_abcdef@h/x",
                     f"psql postgres://u:{S}@db:5432/x", f"curl 'https://h/x?token={S}&a=1'",
                     f"curl -H 'Authorization: Bearer {S}' https://h", f"curl -H 'X-Api-Key: {S}' h",
                     f'curl -H "Cookie: session={S}" h', f"Authorization: token {S}"):
            with self.subTest(text=text):
                self.assertHidden(text, "ghp_abcdef" if "ghp_" in text else S)
        # URL coupée par la troncature, avant le « @ »
        self.assertNotIn("S3cr", redact.mask("git clone https://moi:S3cr…"))

    def test_piped_and_here_strings(self):
        for text in (f"echo {S} | sudo -S ls", f"echo '{S}' | docker login -u a --password-stdin",
                     f"echo 'moi:{S}' | chpasswd", f"printf '%s' {S} | sudo -S -k true",
                     f"sudo -S ls <<< {S}"):
            with self.subTest(text=text):
                self.assertHidden(text)

    def test_nested_shell_quotes(self):
        self.assertHidden(shlex.join(["bash", "-c", f"PASSWORD='{S}' ./x"]))
        self.assertHidden(shlex.join(["sh", "-c", f'curl -H "Authorization: Bearer {S}" h']))
        self.assertHidden(shlex.join(["tool", "--password", f"a b {S}"]))

    def test_recognised_tokens_and_keys(self):
        for token in ("sk-ant-api03-abcdefghijklmnop", "ghp_" + "a1B2" * 9, "AKIAIOSFODNN7EXAMPLE",
                      "AIza" + "x" * 35, "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcDEF123",
                      "aB3" * 20, "tskey-auth-abcdef123456"):
            with self.subTest(token=token):
                self.assertNotIn(token, redact.mask(f"outil {token} fin"))
        pem = "-----BEGIN OPENSSH PRIVATE KEY-----\nAAAAB3Nz\n-----END OPENSSH PRIVATE KEY-----"
        self.assertNotIn("AAAAB3", redact.mask("x " + pem))

    def test_ordinary_commands_are_kept(self):
        for text in ("apt install nginx", "mkdir -p /var/www/site", "cp -pr a b", "ssh -p 2222 hote",
                     "systemctl restart ccs-web.service", "git log 0123456789abcdef0123456789abcdef01234567",
                     "apt-get -y upgrade", "ls /home/u/Work/perso/CCS/ccs_app/server/bridge_machines.py",
                     "git clone https://github.com/a/b", "docker compose up -d", "grep -P 'a.b' f", "git log --author charles",
                     "curl http://localhost:8080/x"):
            with self.subTest(text=text):
                self.assertEqual(redact.mask(text), text)

    def test_clip_masks_before_cutting(self):
        out = redact.clip("x " * 20 + f"--password={S}" , 60)
        self.assertNotIn(S[:6], out)
        self.assertLessEqual(len(out), 60)


if __name__ == "__main__":
    unittest.main()
