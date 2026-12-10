(() => {
  'use strict';

  async function open(ui) {
    const {bridge, modal, closeModal, btn, esc, toast, dialog, live} = ui;
    const $ = id => document.getElementById(id);
    const value = data => esc(data ?? '');
    const input = (name, label, max, initial, kind = 'text') =>
      '<label class="field-label" for="pm-' + name + '">' + label + '</label>' +
      '<input class="input" id="pm-' + name + '" name="' + name + '" type="' + kind +
      '" autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="' + max +
      '" value="' + value(initial) + '">';
    let filter = '';
    let search = '';
    const ensure = () => {
      if (!live()) throw Error('Unlock the vault and try again.');
    };
    const local = async (op, data) => {
      ensure();
      const result = await bridge(op, data);
      ensure();
      return result;
    };
    const on = (id, action) => {
      const control = $(id);
      if (!control) return;
      control.addEventListener('click', async () => {
        control.disabled = true;
        try {
          await action();
        } catch (e) {
          if (live() && $('dialog-error')) $('dialog-error').textContent = e.message;
        } finally {
          if (control.isConnected) control.disabled = false;
        }
      });
    };
    function showCategory(row) {
      modal({
        title: row ? 'Rename category' : 'New category',
        body: input('category-name', 'Name', 64, row?.name),
        confirm: 'Save category',
        submit: async data => {
          filter = await local('savePasswordCategory', {id: row?.id || '', name: data['category-name']});
          await list();
        },
      });
    }
    function confirmRemove(op, data, title, description) {
      modal({
        title, description, confirm: 'Delete',
        submit: async () => {
          await local(op, data);
          if (op === 'deletePasswordCategory') filter = '';
          await list();
        },
      });
    }
    async function editor(item, categories) {
      const requestedFrom = $('dialog-form');
      const row = item ? await local('getPassword', {id: item.id}) : null;
      if (requestedFrom !== $('dialog-form')) return;
      const category = row?.categoryId ?? (filter.length === 32 ? filter : '');
      modal({
        title: row ? 'Edit password' : 'New password',
        body: input('title', 'Title', 120, row?.title) +
          input('username', 'Username', 512, row?.username) +
          input('entry-password', 'Password', 4096, '', 'password') +
          '<div class="btn-row">' + btn('pm-reveal', 'Show password', null) + '</div>' +
          '<details><summary>Generate password</summary><div class="setting-body">' +
          '<label class="field-label" for="pm-length">Length</label>' +
          '<input class="input" id="pm-length" type="number" min="12" max="128" value="24">' +
          ['Lowercase', 'Uppercase', 'Digits', 'Symbols'].map(group =>
            '<label class="choice"><input type="checkbox" data-generator="' +
            group.toLowerCase() + '" checked> ' + group + '</label>').join('') +
          btn('pm-generate', 'Generate', null) + '</div></details>' +
          '<label class="field-label" for="pm-category">Category</label>' +
          '<select class="input" id="pm-category" name="category"><option value="">Uncategorized</option>' +
          categories.map(c => '<option value="' + value(c.id) + '"' +
            (category === c.id ? ' selected' : '') + '>' + value(c.name) + '</option>').join('') +
          '</select><label class="choice"><input type="checkbox" name="favorite" ' +
          (row?.favorite ? 'checked' : '') + '> Favorite</label>' +
          '<details><summary>Website, notes and custom fields</summary><div class="setting-body">' +
          input('url', 'Website', 2048, row?.url) +
          '<label class="field-label" for="pm-notes">Notes</label><textarea class="input" id="pm-notes" name="notes"' +
          ' autocomplete="off" autocapitalize="off" spellcheck="false" maxlength="16384">' +
          '</textarea><div id="pm-fields"></div>' + btn('pm-add-field', 'Add custom field', 'plus') +
          '</div></details><div class="btn-row">' + btn('pm-list', 'Back to passwords', null, 'link-btn') +
          (row ? btn('pm-remove-entry', 'Delete entry', null, 'link-btn') : '') + '</div>',
        confirm: 'Save password',
        submit: async data => {
          const fields = Array.from($('pm-fields').children, group => ({
            label: group.querySelector('input').value,
            value: group.querySelector('textarea').value,
          }));
          await local('savePassword', {entry: {
            id: row?.id || '', title: data.title, username: data.username,
            password: data['entry-password'], url: data.url, notes: data.notes,
            categoryId: data.category, favorite: data.favorite === 'on', fields,
          }});
          toast('Password saved.');
          await list();
        },
      });
      $('pm-entry-password').value = row?.password || '';
      $('pm-notes').value = row?.notes || '';
      let fieldNumber = 0;
      function addField(field) {
        if ($('pm-fields').children.length >= 16) throw Error('Use up to 16 custom fields.');
        const suffix = String(++fieldNumber);
        const group = document.createElement('div');
        group.className = 'setting-body';
        group.innerHTML = input('custom-' + suffix, 'Field label', 64, field?.label) +
          '<label class="field-label" for="pm-value-' + suffix + '">Field value</label>' +
          '<textarea class="input" id="pm-value-' + suffix + '" autocomplete="off" autocapitalize="off"' +
          ' spellcheck="false" maxlength="4096"></textarea>' +
          btn('pm-remove-' + suffix, 'Remove field', null, 'link-btn');
        group.querySelector('textarea').value = field?.value || '';
        $('pm-fields').append(group);
        on('pm-remove-' + suffix, () => group.remove());
        return group;
      }
      for (const field of row?.fields || []) addField(field);
      on('pm-add-field', () => addField().querySelector('input').focus());
      on('pm-reveal', () => {
        const pass = $('pm-entry-password');
        pass.type = pass.type === 'password' ? 'text' : 'password';
        $('pm-reveal').textContent = pass.type === 'password' ? 'Show password' : 'Hide password';
      });
      on('pm-generate', () => {
        const groups = Array.from(dialog.querySelectorAll('[data-generator]:checked'), e => e.dataset.generator);
        $('pm-entry-password').value = window.StillsealPasswordGenerator.generate(Number($('pm-length').value), groups);
        toast('Password generated.');
      });
      on('pm-list', list);
      if (row) on('pm-remove-entry', () => confirmRemove('deletePassword', {id: row.id},
        'Delete password?', 'This removes the saved entry from this vault.'));
    }
    async function list() {
      const requestedFrom = $('dialog-form');
      const records = await local('listPasswords');
      if (requestedFrom !== $('dialog-form')) return;
      const {categories, entries} = records;
      if (filter.length === 32 && !categories.some(c => c.id === filter)) filter = '';
      modal({
        title: 'Passwords',
        body: '<div class="btn-row">' + btn('pm-new', 'New password', 'plus', 'primary') +
          btn('pm-new-category', 'New category', null) + '</div>' +
          '<label class="field-label" for="pm-filter">Category</label><select class="input" id="pm-filter">' +
          [{id: '', name: 'All entries'}, {id: 'favorite', name: 'Favorites'}, {id: 'uncategorized', name: 'Uncategorized'},
            ...categories].map(c => '<option value="' + value(c.id) + '"' +
              (c.id === filter ? ' selected' : '') + '>' + value(c.name) + '</option>').join('') +
          '</select><div id="pm-category-actions" class="btn-row"></div>' +
          '<input type="search" class="input" id="pm-search" aria-label="Search passwords" maxlength="120" spellcheck="false"' +
          ' autocomplete="off" placeholder="Search titles or usernames" value="' + value(search) + '">' +
          '<div id="pm-list-items" class="choices" aria-live="polite"></div>',
      });
      function filterList() {
        const query = search.trim().toLocaleLowerCase();
        const visible = entries.filter(e => (!filter ||
            (filter === 'favorite' && e.favorite) ||
            (filter === 'uncategorized' && !e.categoryId) || filter === e.categoryId) &&
            (!query || e.title.toLocaleLowerCase().includes(query) || e.username.toLocaleLowerCase().includes(query)))
          .sort((a,b) => Number(b.favorite) - Number(a.favorite) || a.title.localeCompare(b.title));
        $('pm-list-items').innerHTML = visible.length ? visible.map((e, index) =>
          '<div class="choice"><span class="row-label"><strong>' + value(e.title) +
          '</strong><small>' + value(e.username) + '</small></span>' +
          '<div class="btn-row">' + btn('pm-edit-' + index, 'Edit', null) +
          btn('pm-copy-' + index, 'Copy', 'copy') + '</div></div>').join('') :
          '<p>No matching entries.</p>';
        visible.forEach((e, index) => {
          on('pm-edit-' + index, () => editor(e, categories));
          on('pm-copy-' + index, async () => {
            await local('copyPassword', {id: e.id});
            toast(ui.copyNotice);
          });
        });
        const category = categories.find(c => c.id === filter);
        $('pm-category-actions').innerHTML = category ? btn('pm-rename-category', 'Rename category', null, 'link-btn') +
          btn('pm-delete-category', 'Delete category', null, 'link-btn') : '';
        if (category) {
          on('pm-rename-category', () => showCategory(category));
          on('pm-delete-category', () => confirmRemove('deletePasswordCategory', {id: category.id},
            'Delete category?', 'Its entries will move to Uncategorized.'));
        }
      }
      $('pm-filter').addEventListener('change', event => { filter = event.target.value; filterList(); });
      $('pm-search').addEventListener('input', event => { search = event.target.value; filterList(); });
      on('pm-new', () => editor(null, categories));
      on('pm-new-category', () => showCategory());
      filterList();
    }
    await list();
  }

  Object.defineProperty(window, 'StillsealPasswords', {value: Object.freeze({open})});
})();
