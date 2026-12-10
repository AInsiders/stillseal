"""Apply the shared UI changes to the assets recovered from Android 0.1.3."""

from pathlib import Path
import sys

assets = Path(sys.argv[1])
app = assets / "app.js"
source = app.read_text()


def change(old, new):
    global source
    if source.count(old) != 1:
        raise ValueError(f"Unexpected number of UI hooks for {old!r}")
    source = source.replace(old, new)


change("    recipients: [],\n", "    recipients: [],\n    privateKeyId: null,\n")
change("        : '') +\n      '<div class=\"form-footer\">' +",
       """        : '<div class="form-sec"><div class="section-heading"><h2>Private key</h2></div>' +
          '<button class="select-button" type="button" id="pick-private-key"><span>' +
          icon('key', 16) + esc(privateChoice(d.privateKeyId)) + '</span>' +
          icon('down', 15) + '</button></div>') +
      '<div class="form-footer">' +""")
change("      '</section><div class=\"vault-settings\">' +",
       """      '</section><div class="vault-settings">' +
      '<section class="panel list-card"><div class="list-head"><h2>Passwords</h2>' +
      btn('open-passwords', 'Manage passwords', 'key') + '</div></section>' +""")
change("  function addContact(qr = false, name = '') {",
       """  function privateChoice(id) {
    if (id === null) return 'Match automatically';
    const choice = vault.identities.find(row => row.id === id);
    return choice ? choice.name + (choice.active === false ? ' (retired)' : '') : 'Selected key unavailable';
  }
  function pickPrivateKey() {
    gate(() => {
      const d = draft.decrypt;
      const options = [{ id: '', name: 'Match automatically' }, ...vault.identities];
      modal({
        title: 'Choose a private key',
        body: '<div class="choices">' + options.map(key =>
          '<label class="choice"><input type="radio" name="privateKey" value="' +
          esc(key.id) + '" ' + (key.id === (d.privateKeyId ?? '') ? 'checked' : '') +
          '><span class="avatar">' + (key.id ? esc(initials(key.name)) : icon('key', 16)) +
          '</span><span class="row-label"><strong>' + esc(key.name) +
          '</strong><small>' + (key.id
            ? (key.active === false ? 'Retired · ' : '') + esc(key.id.slice(0, 24)) + '…'
            : 'Try the private keys in your vault.') + '</small></span></label>',
        ).join('') + '</div>',
        confirm: 'Apply selection',
        submit: async ({ privateKey }) => {
          if (d !== draft.decrypt || !vault.unlocked) throw Error('Unlock the vault and try again.');
          if (privateKey === undefined || (privateKey && !vault.identities.some(key => key.id === privateKey)))
            throw Error('Choose an available key or use automatic matching.');
          d.privateKeyId = privateKey || null;
          d.error = '';
          d.result = null;
          closeModal();
          render();
          $('pick-private-key')?.focus();
        },
      });
    });
  }
  function addContact(qr = false, name = '') {""")
change("        data.signerId = d.signed ? d.signer : null;\n      }",
       """        data.signerId = d.signed ? d.signer : null;
      } else {
        data.privateKeyId = d.privateKeyId;
      }""")
change("      case 'pick-recipients':\n        pickRecipients();",
       """      case 'pick-private-key':
        pickPrivateKey();
        break;
      case 'open-passwords':
        await window.StillsealPasswords.open({
          bridge, modal, closeModal, btn, esc, toast, dialog,
          live: () => vault.unlocked && page === 'vault',
          copyNotice: 'Copied. Clipboard clears automatically.',
        });
        break;
      case 'pick-recipients':
        pickRecipients();""")
change("    if (page === 'encrypt' && isArchive) page = 'decrypt';\n", "")
app.write_text(source)

page = assets / "index.html"
html = page.read_text()
old = '<script src="./app.js" defer></script>'
assert html.count(old) == 1
page.write_text(html.replace(old, '<script src="./password-generator.js" defer></script>\n'
                            '    <script src="./passwords.js" defer></script>\n    ' + old))
