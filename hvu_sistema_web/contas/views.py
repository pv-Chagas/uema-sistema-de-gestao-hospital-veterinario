from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.forms import SetPasswordForm
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse, reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, FormView, ListView, UpdateView

from auditoria.models import RegistroAuditoria
from auditoria.servicos import AuditarAcessoMixin
from core.permissoes import PerfilRequeridoMixin

from .forms import FiltroUsuariosForm, LoginForm, UsuarioCriacaoForm, UsuarioEdicaoForm
from .models import Perfil, Usuario


class LoginView(auth_views.LoginView):
    template_name = 'contas/login.html'
    authentication_form = LoginForm
    redirect_authenticated_user = True


class LogoutView(auth_views.LogoutView):
    """Encerra a sessão (somente via POST, com proteção CSRF)."""


class MinhaSenhaView(auth_views.PasswordChangeView):
    """Qualquer usuário autenticado altera a própria senha."""

    template_name = 'contas/minha_senha.html'
    success_url = reverse_lazy('core:inicio')

    def form_valid(self, form):
        messages.success(self.request, 'Senha alterada com sucesso.')
        return super().form_valid(form)


# Gestão de usuários e perfis – UC16 / RF02 (somente Administrador)


class AdministradorMixin(PerfilRequeridoMixin):
    perfis_permitidos = (Perfil.ADMINISTRADOR,)


class UsuarioListView(AdministradorMixin, ListView):
    template_name = 'contas/usuario_lista.html'
    context_object_name = 'usuarios'
    paginate_by = 20

    def get_queryset(self):
        usuarios = Usuario.objects.select_related('profissional')
        self.filtro = FiltroUsuariosForm(self.request.GET or None)
        if self.filtro.is_valid():
            dados = self.filtro.cleaned_data
            if dados['q']:
                termo = dados['q'].strip()
                usuarios = usuarios.filter(
                    Q(first_name__icontains=termo)
                    | Q(last_name__icontains=termo)
                    | Q(email__icontains=termo)
                    | Q(profissional__matricula__icontains=termo)
                )
            if dados['perfil']:
                usuarios = usuarios.filter(perfil=dados['perfil'])
            if dados['situacao']:
                usuarios = usuarios.filter(is_active=dados['situacao'] == 'ativos')
        return usuarios

    def get_context_data(self, **kwargs):
        return super().get_context_data(filtro=self.filtro, **kwargs)


class UsuarioDetailView(AdministradorMixin, AuditarAcessoMixin, DetailView):
    model = Usuario
    template_name = 'contas/usuario_detalhe.html'
    context_object_name = 'usuario_exibido'

    def get_queryset(self):
        return Usuario.objects.select_related('profissional')

    def get_context_data(self, **kwargs):
        historico = RegistroAuditoria.objects.filter(
            Q(entidade=Usuario._meta.label, objeto_id=str(self.object.pk)) | Q(usuario=self.object)
        )[:10]
        return super().get_context_data(historico=historico, **kwargs)


class UsuarioCreateView(AdministradorMixin, CreateView):
    model = Usuario
    form_class = UsuarioCriacaoForm
    template_name = 'contas/usuario_form.html'

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, f'Usuário {self.object.nome_exibicao} cadastrado.')
        return resposta

    def get_success_url(self):
        return reverse('contas:usuario_detalhe', args=[self.object.pk])


class UsuarioUpdateView(AdministradorMixin, UpdateView):
    model = Usuario
    form_class = UsuarioEdicaoForm
    template_name = 'contas/usuario_form.html'
    context_object_name = 'usuario_exibido'

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'editor': self.request.user}

    def form_valid(self, form):
        resposta = super().form_valid(form)
        messages.success(self.request, 'Dados do usuário atualizados.')
        return resposta

    def get_success_url(self):
        return reverse('contas:usuario_detalhe', args=[self.object.pk])


class UsuarioSituacaoView(AdministradorMixin, View):
    """Ativa ou desativa o usuário (RF02). Usuários não são excluídos para preservar a auditoria."""

    http_method_names = ['post']

    def post(self, request, pk):
        usuario = get_object_or_404(Usuario, pk=pk)
        if usuario.pk == request.user.pk:
            messages.error(request, 'Você não pode desativar o seu próprio usuário.')
        else:
            usuario.is_active = not usuario.is_active
            usuario.save(update_fields=['is_active'])
            situacao = 'ativado' if usuario.is_active else 'desativado'
            messages.success(request, f'Usuário {usuario.nome_exibicao} {situacao}.')
        return redirect('contas:usuario_detalhe', pk=usuario.pk)


class UsuarioSenhaView(AdministradorMixin, FormView):
    """Administrador define uma nova senha para o usuário."""

    template_name = 'contas/usuario_senha.html'
    form_class = SetPasswordForm

    def dispatch(self, request, *args, **kwargs):
        self.usuario = get_object_or_404(Usuario, pk=kwargs['pk'])
        return super().dispatch(request, *args, **kwargs)

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.usuario}

    def get_context_data(self, **kwargs):
        return super().get_context_data(usuario_exibido=self.usuario, **kwargs)

    def form_valid(self, form):
        form.save()
        messages.success(self.request, f'Senha de {self.usuario.nome_exibicao} redefinida.')
        return redirect('contas:usuario_detalhe', pk=self.usuario.pk)
