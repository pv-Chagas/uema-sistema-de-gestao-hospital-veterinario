// Atualiza a fila automaticamente (RF09) sem recarregar a página inteira.
document.addEventListener('DOMContentLoaded', function () {
  var painel = document.getElementById('fila');
  if (!painel || !window.fetch) return;
  var intervalo = (parseInt(painel.dataset.intervalo, 10) || 15) * 1000;

  function atualizar() {
    if (document.hidden) return; // não consulta o servidor com a aba em segundo plano
    fetch(painel.dataset.url, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } })
      .then(function (resposta) {
        if (resposta.redirected || !resposta.ok) {
          // sessão expirada (RNF07) ou erro: recarrega para mostrar o login/mensagem
          if (resposta.redirected) window.location.reload();
          return null;
        }
        return resposta.text();
      })
      .then(function (html) { if (html !== null) painel.innerHTML = html; })
      .catch(function () {});
  }

  setInterval(atualizar, intervalo);
  document.addEventListener('visibilitychange', function () { if (!document.hidden) atualizar(); });
});
