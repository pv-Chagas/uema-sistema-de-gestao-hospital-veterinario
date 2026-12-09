// Oculta "Dados profissionais" para perfis que não os usam (ex.: Tutor).
// Sem JavaScript a seção continua visível; o servidor ignora esses campos para o Tutor.
document.addEventListener('DOMContentLoaded', function () {
  var perfil = document.getElementById('id_perfil');
  var secao = document.getElementById('dados-profissionais');
  if (!perfil || !secao) return;

  var perfisSemDados = (secao.dataset.perfisSemDados || '').split(',');

  function atualizar() {
    secao.hidden = perfisSemDados.indexOf(perfil.value) !== -1;
  }

  perfil.addEventListener('change', atualizar);
  atualizar();
});
