from django.views.generic import ListView

from contas.models import Perfil
from core.horario import intervalo_do_dia
from core.permissoes import PerfilRequeridoMixin

from .forms import FiltroAuditoriaForm
from .models import RegistroAuditoria


class AuditoriaListView(PerfilRequeridoMixin, ListView):
    """Consulta do log de auditoria (RF24), somente leitura."""

    perfis_permitidos = (Perfil.ADMINISTRADOR,)
    template_name = 'auditoria/lista.html'
    context_object_name = 'registros'
    paginate_by = 50

    def get_queryset(self):
        registros = RegistroAuditoria.objects.select_related('usuario')
        self.filtro = FiltroAuditoriaForm(self.request.GET or None)
        if self.filtro.is_valid():
            dados = self.filtro.cleaned_data
            if dados['usuario']:
                registros = registros.filter(usuario_email__icontains=dados['usuario'].strip())
            if dados['acao']:
                registros = registros.filter(acao=dados['acao'])
            if dados['entidade']:
                registros = registros.filter(entidade__icontains=dados['entidade'].strip())
            if dados['inicio']:
                registros = registros.filter(data_hora__gte=intervalo_do_dia(dados['inicio'])[0])
            if dados['fim']:
                registros = registros.filter(data_hora__lt=intervalo_do_dia(dados['fim'])[1])
        return registros

    def get_context_data(self, **kwargs):
        return super().get_context_data(filtro=self.filtro, **kwargs)
