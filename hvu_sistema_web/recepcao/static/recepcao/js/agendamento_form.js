// Desabilita os horários já ocupados do veterinário escolhido (RF06).
// O servidor valida de novo ao salvar; isto só evita tentativas inúteis.
document.addEventListener('DOMContentLoaded', function () {
  var form = document.querySelector('form[data-url-ocupados]');
  if (!form || !window.fetch) return;
  var data = form.querySelector('#id_data');
  var veterinario = form.querySelector('#id_veterinario');
  var horario = form.querySelector('#id_horario');
  if (!data || !veterinario || !horario) return;

  function atualizar() {
    Array.prototype.forEach.call(horario.options, function (opcao) {
      opcao.disabled = false;
      opcao.textContent = opcao.value || opcao.textContent;
    });
    horario.options[0].textContent = 'Selecione';
    if (!data.value || !veterinario.value) return;

    var params = new URLSearchParams({ data: data.value, veterinario: veterinario.value });
    if (form.dataset.ignorar) params.set('ignorar', form.dataset.ignorar);

    fetch(form.dataset.urlOcupados + '?' + params.toString(), { credentials: 'same-origin' })
      .then(function (resposta) { return resposta.ok ? resposta.json() : { ocupados: [] }; })
      .then(function (json) {
        Array.prototype.forEach.call(horario.options, function (opcao) {
          if (json.ocupados.indexOf(opcao.value) !== -1) {
            opcao.disabled = true;
            opcao.textContent = opcao.value + ' (ocupado)';
          }
        });
      })
      .catch(function () {});
  }

  data.addEventListener('change', atualizar);
  veterinario.addEventListener('change', atualizar);
  atualizar();
});
