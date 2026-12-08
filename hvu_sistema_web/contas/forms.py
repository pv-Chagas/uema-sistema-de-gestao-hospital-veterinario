from django import forms
from django.conf import settings
from django.contrib.auth.forms import AuthenticationForm, SetPasswordMixin
from django.db import transaction

from .models import PERFIS_PROFISSIONAIS, Perfil, Profissional, TentativaLogin, Usuario

CAMPOS_PROFISSIONAIS = ('matricula', 'cargo', 'crmv')


class LoginForm(AuthenticationForm):
    """Login por e-mail e senha (RF01) com aviso de bloqueio temporário (RNF07)."""

    username = forms.EmailField(
        label='E-mail',
        widget=forms.EmailInput(attrs={'autofocus': True, 'autocomplete': 'email'}),
    )

    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': 'E-mail ou senha incorretos.',
        'inactive': 'Este usuário está desativado.',
        'bloqueado': (
            'Acesso bloqueado temporariamente após %(tentativas)d tentativas inválidas. '
            'Tente novamente em %(minutos)d minutos.'
        ),
    }

    def clean(self):
        email = self.cleaned_data.get('username')
        if email and TentativaLogin.esta_bloqueado(email):
            raise self.erro_bloqueio()
        try:
            return super().clean()
        except forms.ValidationError:
            if email and TentativaLogin.esta_bloqueado(email):
                raise self.erro_bloqueio() from None
            raise

    def erro_bloqueio(self):
        return forms.ValidationError(
            self.error_messages['bloqueado'],
            code='bloqueado',
            params={
                'tentativas': settings.LOGIN_MAX_TENTATIVAS,
                'minutos': settings.LOGIN_BLOQUEIO_MINUTOS,
            },
        )


class UsuarioFormBase(forms.ModelForm):
    """Dados do usuário e, para a equipe do hospital, os dados de Profissional (RF02)."""

    matricula = forms.CharField(label='Matrícula', max_length=30, required=False)
    cargo = forms.CharField(label='Cargo', max_length=80, required=False)
    crmv = forms.CharField(
        label='CRMV', max_length=20, required=False, help_text='Obrigatório para médicos-veterinários.'
    )

    class Meta:
        model = Usuario
        fields = ['first_name', 'last_name', 'email', 'perfil']
        labels = {'first_name': 'Nome', 'last_name': 'Sobrenome', 'email': 'E-mail'}
        widgets = {'email': forms.EmailInput(attrs={'autocomplete': 'off'})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields[
            'perfil'
        ].help_text = 'Recepção, técnico, veterinário, professor e direção exigem matrícula e cargo.'
        profissional = self.instance.dados_profissionais if self.instance.pk else None
        if profissional:
            for campo in CAMPOS_PROFISSIONAIS:
                self.initial.setdefault(campo, getattr(profissional, campo))

    def clean_email(self):
        email = Usuario.objects.normalize_email(self.cleaned_data['email'])
        if Usuario.objects.filter(email__iexact=email).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError('Já existe um usuário com este e-mail.')
        return email

    def clean_matricula(self):
        matricula = self.cleaned_data['matricula'].strip()
        if (
            matricula
            and Profissional.objects.filter(matricula__iexact=matricula).exclude(usuario_id=self.instance.pk).exists()
        ):
            raise forms.ValidationError('Esta matrícula já pertence a outro usuário.')
        return matricula

    def clean(self):
        dados = super().clean()
        perfil = dados.get('perfil')
        if perfil in PERFIS_PROFISSIONAIS:
            for campo in ('matricula', 'cargo'):
                if not dados.get(campo):
                    self.add_error(campo, 'Obrigatório para este perfil.')
        if perfil == Perfil.VETERINARIO and not dados.get('crmv'):
            self.add_error('crmv', 'Obrigatório para médicos-veterinários.')
        return dados

    def salvar_profissional(self, usuario):
        if usuario.perfil == Perfil.TUTOR or not self.cleaned_data.get('matricula'):
            return None
        profissional, _ = Profissional.objects.update_or_create(
            usuario=usuario,
            defaults={campo: self.cleaned_data.get(campo, '').strip() for campo in CAMPOS_PROFISSIONAIS},
        )
        return profissional


class UsuarioCriacaoForm(SetPasswordMixin, UsuarioFormBase):
    password1, password2 = SetPasswordMixin.create_password_fields(
        label1='Senha inicial', label2='Confirmação da senha'
    )

    def clean(self):
        self.validate_passwords()
        return super().clean()

    def _post_clean(self):
        super()._post_clean()
        self.validate_password_for_user(self.instance)

    @transaction.atomic
    def save(self, commit=True):
        usuario = super().save(commit=False)
        usuario.set_password(self.cleaned_data['password1'])
        usuario.save()
        self.salvar_profissional(usuario)
        return usuario


class UsuarioEdicaoForm(UsuarioFormBase):
    def __init__(self, *args, editor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if editor is not None and editor.pk == self.instance.pk:
            self.fields['perfil'].disabled = True
            self.fields['perfil'].help_text = 'Você não pode alterar o seu próprio perfil.'

    @transaction.atomic
    def save(self, commit=True):
        usuario = super().save()
        self.salvar_profissional(usuario)
        return usuario


class FiltroUsuariosForm(forms.Form):
    q = forms.CharField(label='Buscar', required=False, help_text='Nome, e-mail ou matrícula.')
    perfil = forms.ChoiceField(label='Perfil', required=False, choices=[('', 'Todos')] + Perfil.choices)
    situacao = forms.ChoiceField(
        label='Situação',
        required=False,
        choices=[('', 'Todos'), ('ativos', 'Ativos'), ('inativos', 'Inativos')],
    )
