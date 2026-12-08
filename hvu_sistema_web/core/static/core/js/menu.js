// Menu recolhível em telas pequenas (RNF01). Sem JavaScript, o menu fica sempre visível.
document.documentElement.classList.add('js');

document.addEventListener('DOMContentLoaded', function () {
  var botao = document.querySelector('.topo__menu-botao');
  var menu = document.getElementById('menu-principal');
  if (!botao || !menu) return;

  botao.addEventListener('click', function () {
    var aberto = botao.getAttribute('aria-expanded') === 'true';
    botao.setAttribute('aria-expanded', String(!aberto));
    menu.classList.toggle('menu--aberto', !aberto);
  });

  document.addEventListener('keydown', function (evento) {
    if (evento.key === 'Escape' && menu.classList.contains('menu--aberto')) {
      botao.setAttribute('aria-expanded', 'false');
      menu.classList.remove('menu--aberto');
      botao.focus();
    }
  });
});
