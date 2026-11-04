# -*- coding: utf-8 -*-
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestTranslations(TransactionCase):
    """i18n/<lang>.po ships for ten languages; Odoo loads the file of each active language."""

    LABELS = {
        'fr_FR': "Approbation de l'inscription",
        'es_ES': 'Aprobación del registro',
        'de_DE': 'Registrierungsfreigabe',
        'it_IT': "Approvazione dell'iscrizione",
        'pt_BR': 'Aprovação do cadastro',
        'nl_NL': 'Goedkeuring van aanmelding',
        'zh_CN': '注册审批',
        'ja_JP': '登録承認',
        'ar_001': 'الموافقة على التسجيل',
        'ru_RU': 'Одобрение регистрации',
    }

    def _load(self, lang):
        self.env['res.lang']._activate_lang(lang)
        self.env['ir.module.module']._load_module_terms(['website_signup_moderation'], [lang], overwrite=True)
        self.env.invalidate_all()

    def _label(self, lang):
        env = self.env(context=dict(self.env.context, lang=lang))
        return self.env['ir.model.fields']._get('res.users', 'signup_approval_state').with_env(env).field_description

    def test_label_translated_in_every_language(self):
        for lang, label in self.LABELS.items():
            with self.subTest(lang=lang):
                self._load(lang)
                self.assertEqual(self._label(lang), label)

    def test_regional_variant_uses_base_language_file(self):
        # es_MX has no file of its own: Odoo falls back to es.po
        self._load('es_MX')
        self.assertEqual(self._label('es_MX'), self.LABELS['es_ES'])

    def test_language_without_file_stays_english(self):
        self._load('sv_SE')
        self.assertEqual(self._label('sv_SE'), 'Sign-up Approval')
