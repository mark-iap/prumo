const ROTULO = {
  na_fila: "na fila",
  em_curso: "em curso",
  aguardando_revisao: "aguardando revisão",
  conferida: "conferida",
  descartada: "descartada",
};

const memoria = {};
let ultimo = null;
let erroLocal = "";
let verArvore = false;
let aba = "diff";
let comentarioAberto = "";
let rascunhoComentario = "";
let assinaturaDiff = "";
let voo = false;

const $ = (id) => document.getElementById(id);

function mudou(chave, valor) {
  if (memoria[chave] === valor) return false;
  memoria[chave] = valor;
  return true;
}

async function pedir(url, opcoes) {
  const resposta = await fetch(url, opcoes);
  const corpo = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new Error(corpo.erro || "Falha na bancada.");
  return corpo;
}

async function enviar(url, corpo, metodo = "POST") {
  try {
    const dados = await pedir(url, {
      method: metodo,
      headers: { "Content-Type": "application/json" },
      body: metodo === "DELETE" ? undefined : JSON.stringify(corpo || {}),
    });
    erroLocal = "";
    ultimo = dados;
    pintar(dados);
    return dados;
  } catch (exc) {
    erroLocal = exc.message;
    pintarAviso();
    throw exc;
  }
}

async function atualizar() {
  if (voo) return;
  voo = true;
  try {
    const dados = await pedir("/api/painel" + (verArvore ? "?arvore=1" : ""));
    ultimo = dados;
    pintar(dados);
  } catch (exc) {
    $("status").textContent = "Sem ligação com a bancada.";
  } finally {
    voo = false;
  }
}

function pintar(dados) {
  renderProjetos(dados);
  renderTarefas(dados);
  renderCabeca(dados);
  renderPlano(dados);
  renderFio(dados);
  renderPermissao(dados);
  renderComposer(dados);
  renderResultado(dados);
  renderStatus(dados);
  pintarAviso();
}

function renderProjetos(dados) {
  const assinatura = JSON.stringify(dados.projetos || []);
  if (!mudou("projetos", assinatura)) return;
  const lista = $("projetos");
  lista.replaceChildren();
  for (const projeto of dados.projetos || []) {
    const item = document.createElement("li");
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "item" + (projeto.ativo ? " ativo" : "");
    const nome = document.createElement("span");
    nome.className = "nome-item";
    const forte = document.createElement("strong");
    forte.textContent = projeto.nome;
    const caminho = document.createElement("small");
    caminho.textContent = projeto.caminho;
    nome.append(forte, caminho);
    botao.append(nome);
    botao.addEventListener("click", () => enviar("/api/projetos/" + projeto.id, {}));
    const fechar = document.createElement("button");
    fechar.type = "button";
    fechar.className = "x";
    fechar.textContent = "×";
    fechar.title = "Tirar da bancada";
    fechar.addEventListener("click", (evento) => {
      evento.stopPropagation();
      enviar("/api/projetos/" + projeto.id, null, "DELETE");
    });
    item.append(botao, fechar);
    lista.append(item);
  }
}

function renderTarefas(dados) {
  const assinatura = JSON.stringify(dados.tarefas || []) + (dados.selecionada || "");
  if (!mudou("tarefas", assinatura)) return;
  const lista = $("tarefas");
  lista.replaceChildren();
  if (!(dados.tarefas || []).length) {
    const vazio = document.createElement("li");
    vazio.className = "vazio";
    vazio.textContent = dados.ativo ? "Nenhuma tarefa neste repositório." : "Abra um repositório.";
    lista.append(vazio);
    return;
  }
  for (const tarefa of dados.tarefas) {
    const item = document.createElement("li");
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "tarefa" + (tarefa.id === dados.selecionada ? " ativa" : "");
    const ponto = document.createElement("i");
    ponto.className = "ponto estado-" + tarefa.estado;
    const nome = document.createElement("span");
    nome.className = "nome-item";
    const forte = document.createElement("strong");
    forte.textContent = tarefa.titulo;
    const detalhe = document.createElement("small");
    detalhe.textContent = ROTULO[tarefa.estado] + (tarefa.modo_plano ? " · plano" : "");
    nome.append(forte, detalhe);
    botao.append(ponto, nome);
    botao.addEventListener("click", () => enviar("/api/tarefas/" + tarefa.id + "/selecionar", {}));
    item.append(botao);
    lista.append(item);
  }
}

function renderCabeca(dados) {
  const tarefa = dados.tarefa;
  const assinatura = JSON.stringify({
    id: tarefa && tarefa.id,
    estado: tarefa && tarefa.estado,
    modo: tarefa && tarefa.modo_plano,
    titulo: tarefa && tarefa.titulo,
    ocupado: dados.ocupado,
    ativo: dados.ativo,
  });
  if (!mudou("cabeca", assinatura)) return;
  const cabeca = $("cabeca");
  cabeca.replaceChildren();
  if (!dados.ativo) {
    cabeca.append(paragrafo("Abra um repositório. A bancada trabalha numa pasta de cada vez."));
    return;
  }
  if (!tarefa) {
    cabeca.append(paragrafo("Abra uma tarefa. A intenção, o diff e o teste ficam lado a lado."));
    return;
  }
  const bloco = document.createElement("div");
  const titulo = document.createElement("h1");
  titulo.textContent = tarefa.titulo;
  const estado = document.createElement("div");
  estado.className = "estado-txt";
  estado.textContent = ROTULO[tarefa.estado] + (tarefa.modo_plano ? " · plano" : "");
  bloco.append(titulo, estado);
  const acoes = document.createElement("div");
  acoes.className = "acoes";
  if (tarefa.estado === "na_fila") {
    acoes.append(botao("Começar", () => enviar("/api/tarefas/" + tarefa.id + "/mensagem", { texto: "" }), dados.ocupado));
  }
  if (tarefa.modo_plano && tarefa.estado !== "na_fila" && tarefa.estado !== "descartada") {
    acoes.append(botao("Aprovar plano e implementar", () => enviar("/api/tarefas/" + tarefa.id + "/plano/aprovar", {}), dados.ocupado));
  }
  if (tarefa.estado !== "descartada") {
    acoes.append(botao("Descartar", () => enviar("/api/tarefas/" + tarefa.id + "/descartar", {}), false, true));
  }
  cabeca.append(bloco, acoes);
}

function renderPlano(dados) {
  const tarefa = dados.tarefa;
  const plano = (tarefa && tarefa.plano) || "";
  const modo = !!(tarefa && tarefa.modo_plano);
  if (!mudou("plano", plano + "|" + modo + "|" + (tarefa && tarefa.id))) return;
  const caixa = $("plano");
  if (!tarefa || (!plano && !modo)) {
    caixa.hidden = true;
    caixa.replaceChildren();
    return;
  }
  caixa.hidden = false;
  const titulo = document.createElement("h2");
  titulo.textContent = "Plano";
  const pre = document.createElement("pre");
  pre.textContent = plano || "O plano aparece aqui quando o modelo chamar atualizar_plano.";
  caixa.replaceChildren(titulo, pre);
}

function renderFio(dados) {
  const tarefa = dados.tarefa;
  const assinatura = JSON.stringify({
    id: tarefa && tarefa.id,
    mensagens: tarefa && tarefa.mensagens,
    parcial: tarefa && tarefa.parcial,
    raciocinio: tarefa && tarefa.parcial_raciocinio,
  });
  if (!mudou("fio", assinatura)) return;
  const fio = $("fio");
  const perto = fio.scrollHeight - fio.scrollTop - fio.clientHeight < 48;
  fio.replaceChildren();
  if (!tarefa) {
    fio.append(paragrafo("O fio da tarefa aparece no centro. O diff fica aberto à direita."));
    return;
  }
  if (!(tarefa.mensagens || []).length && !tarefa.parcial) {
    const vazio = paragrafo(tarefa.intencao);
    vazio.classList.add("msg", "msg-user");
    fio.append(vazio);
  }
  for (const mensagem of tarefa.mensagens || []) fio.append(blocoMensagem(mensagem));
  if (tarefa.parcial || tarefa.parcial_raciocinio) {
    fio.append(blocoMensagem({
      role: "assistant",
      content: tarefa.parcial || "",
      raciocinio: tarefa.parcial_raciocinio || "",
    }));
  }
  if (perto) fio.scrollTop = fio.scrollHeight;
}

function blocoMensagem(mensagem) {
  const artigo = document.createElement("article");
  artigo.className = "msg msg-" + (mensagem.role || "user");
  if (mensagem.role === "tool") {
    artigo.append(detalhe(mensagem.tool_name || "ferramenta", mensagem.content || ""));
    return artigo;
  }
  if (mensagem.raciocinio) artigo.append(detalhe("raciocínio", mensagem.raciocinio));
  if (mensagem.content) {
    const texto = document.createElement("p");
    texto.textContent = mensagem.content;
    artigo.append(texto);
  }
  for (const chamada of mensagem.tool_calls || []) {
    artigo.append(detalhe(chamada.nome || "ferramenta", JSON.stringify(chamada.argumentos || {}, null, 2)));
  }
  return artigo;
}

function renderPermissao(dados) {
  const pendente = dados.tarefa && dados.tarefa.pendente;
  const assinatura = JSON.stringify(pendente || null);
  if (!mudou("perm", assinatura)) return;
  const caixa = $("permissao");
  caixa.replaceChildren();
  if (!pendente) {
    caixa.hidden = true;
    return;
  }
  caixa.hidden = false;
  const titulo = document.createElement("h2");
  titulo.textContent = pendente.nome === "executar" ? "Executar comando" : "Escrever arquivo";
  const pre = document.createElement("pre");
  const args = pendente.argumentos || {};
  pre.textContent = pendente.nome === "executar" ? (args.comando || "") : ((args.caminho || "") + "\n" + (args.conteudo || ""));
  const acoes = document.createElement("div");
  acoes.className = "perm-acoes";
  const id = dados.tarefa.id;
  acoes.append(
    botao("Permitir", () => enviar("/api/tarefas/" + id + "/permissao", { permitir: true, nesta_tarefa: false })),
    botao("Permitir nesta tarefa", () => enviar("/api/tarefas/" + id + "/permissao", { permitir: true, nesta_tarefa: true }), false, true),
    botao("Recusar", () => enviar("/api/tarefas/" + id + "/permissao", { permitir: false, nesta_tarefa: false }), false, true),
  );
  caixa.append(titulo, pre, acoes);
}

function renderComposer(dados) {
  const tarefa = dados.tarefa;
  const modelo = $("modelo-ativo");
  const ajustes = dados.ajustes || {};
  modelo.textContent = ajustes.modelo ? ajustes.modelo : "sem modelo";
  const escrita = $("perm-escrita");
  const comando = $("perm-comando");
  if (tarefa && document.activeElement !== escrita) escrita.value = tarefa.permissao_escrita || "perguntar";
  if (tarefa && document.activeElement !== comando) comando.value = tarefa.permissao_comando || "perguntar";
  const bloqueado = !tarefa || tarefa.estado === "descartada" || dados.ocupado;
  $("mensagem").disabled = bloqueado;
  $("enviar").disabled = bloqueado;
  escrita.disabled = !tarefa;
  comando.disabled = !tarefa;
}

function renderResultado(dados) {
  $("aba-diff").classList.toggle("ativa", aba === "diff");
  $("aba-teste").classList.toggle("ativa", aba === "teste");
  $("diff").hidden = aba !== "diff";
  $("teste").hidden = aba !== "teste";
  const tarefa = dados.tarefa;
  const tocou = !!(tarefa && (tarefa.arquivos_tocados || []).length);
  $("alternar-arvore").disabled = !tocou;
  $("alternar-arvore").textContent = !tocou ? "Árvore" : verArvore ? "Árvore inteira" : "Desta tarefa";
  const podeConferir = !!(tarefa && !dados.ocupado && !tarefa.modo_plano && tarefa.estado !== "descartada" && tarefa.verificacao);
  $("conferir").disabled = !podeConferir;
  renderDiff(dados);
  renderTeste(dados);
}

function renderDiff(dados) {
  const diff = dados.diff || { trechos: [], vazio: true };
  const assinatura = JSON.stringify(diff) + "|" + comentarioAberto + "|" + ((dados.tarefa && dados.tarefa.id) || "");
  if (assinatura === assinaturaDiff) return;
  assinaturaDiff = assinatura;
  const caixa = $("diff");
  caixa.replaceChildren();
  if (!dados.tarefa) {
    caixa.append(paragrafo("O diff abre junto com a tarefa."));
    return;
  }
  if (diff.erro) caixa.append(paragrafo(diff.erro));
  const tocou = (dados.tarefa.arquivos_tocados || []).length > 0;
  if (!tocou && !diff.vazio) caixa.append(paragrafo("Nenhum arquivo desta tarefa ainda. A árvore de trabalho está visível."));
  if (diff.vazio || !(diff.trechos || []).length) {
    caixa.append(paragrafo(verArvore ? "A árvore de trabalho não tem diff." : "Esta tarefa ainda não tem diff."));
    return;
  }
  if (diff.truncado) caixa.append(paragrafo("Diff truncado."));
  for (const grupo of agrupar(diff.trechos)) {
    const secao = document.createElement("section");
    secao.className = "arquivo";
    const titulo = document.createElement("h3");
    titulo.textContent = grupo.arquivo;
    secao.append(titulo);
    for (const trecho of grupo.trechos) {
      secao.append(blocoTrecho(dados.tarefa.id, trecho));
    }
    caixa.append(secao);
  }
}

function blocoTrecho(tarefaId, trecho) {
  const secao = document.createElement("div");
  secao.className = "trecho";
  const pre = document.createElement("pre");
  pre.className = "diff";
  for (const linha of (trecho.texto || "").split("\n")) {
    const div = document.createElement("div");
    div.className = "dl";
    if (linha.startsWith("+") && !linha.startsWith("+++")) div.classList.add("add");
    else if (linha.startsWith("-") && !linha.startsWith("---")) div.classList.add("del");
    else if (linha.startsWith("@@") || linha.startsWith("diff") || linha.startsWith("index") || linha.startsWith("---") || linha.startsWith("+++")) div.classList.add("meta");
    div.textContent = linha || " ";
    pre.append(div);
  }
  secao.append(pre);
  if (comentarioAberto === trecho.id) {
    const form = document.createElement("form");
    form.className = "comentario";
    const campo = document.createElement("textarea");
    campo.rows = 3;
    campo.value = rascunhoComentario;
    campo.placeholder = "O que este trecho precisa mudar.";
    campo.addEventListener("input", () => {
      rascunhoComentario = campo.value;
    });
    const enviarComentario = botao("Enviar comentário", null);
    enviarComentario.type = "submit";
    form.append(campo, enviarComentario);
    form.addEventListener("submit", (evento) => {
      evento.preventDefault();
      const texto = campo.value;
      comentarioAberto = "";
      rascunhoComentario = "";
      assinaturaDiff = "";
      enviar("/api/tarefas/" + tarefaId + "/comentario", { trecho: trecho.id, texto, arvore: verArvore });
    });
    secao.append(form);
    queueMicrotask(() => campo.focus());
  } else {
    const abrir = document.createElement("button");
    abrir.type = "button";
    abrir.className = "comentar";
    abrir.textContent = "Comentar";
    abrir.addEventListener("click", () => {
      comentarioAberto = trecho.id;
      rascunhoComentario = "";
      assinaturaDiff = "";
      if (ultimo) renderDiff(ultimo);
    });
    secao.append(abrir);
  }
  return secao;
}

function renderTeste(dados) {
  const tarefa = dados.tarefa;
  const assinatura = JSON.stringify(tarefa && { teste: tarefa.teste, saida: tarefa.teste_saida, verificacao: tarefa.verificacao });
  if (!mudou("teste", assinatura)) return;
  const caixa = $("teste");
  caixa.replaceChildren();
  if (!tarefa) {
    caixa.append(paragrafo("A saída da verificação aparece aqui."));
    return;
  }
  if (!tarefa.verificacao) {
    caixa.append(paragrafo("Esta tarefa não tem comando de verificação."));
    return;
  }
  const comando = document.createElement("p");
  comando.className = "mono";
  comando.textContent = tarefa.verificacao;
  caixa.append(comando);
  if (!tarefa.teste) {
    caixa.append(paragrafo("Ainda não conferida."));
    return;
  }
  const codigo = document.createElement("p");
  codigo.textContent = "código " + tarefa.teste.codigo;
  const pre = document.createElement("pre");
  pre.textContent = tarefa.teste_saida || "(sem saída)";
  caixa.append(codigo, pre);
}

function renderStatus(dados) {
  const tarefa = dados.tarefa;
  const ajustes = dados.ajustes || {};
  const janela = (tarefa && tarefa.janela) || ajustes.janela_efetiva || ajustes.janela || "—";
  let ocupacao = "janela " + (ajustes.janela_efetiva || ajustes.janela || "—");
  if (tarefa && tarefa.ocupacao_medida) ocupacao = "medido " + tarefa.ocupacao_medida + "/" + janela;
  else if (tarefa && tarefa.ocupacao_estimada) ocupacao = "estimado " + tarefa.ocupacao_estimada + "/" + janela;
  const presos = (dados.presos || []).map((item) => item.nome + " " + item.tokens).join(" · ");
  let teste = "sem verificação";
  if (tarefa && tarefa.teste) teste = tarefa.teste.comando + " · " + (tarefa.teste.ok ? "ok" : "falhou");
  else if (tarefa && tarefa.verificacao) teste = tarefa.verificacao;
  const modelo = ajustes.modelo || "sem modelo";
  const ramo = dados.ramo || "sem git";
  const falha = dados.disponivel ? "" : "modelo indisponível";
  const texto = [modelo, ocupacao, ramo, teste, presos && "presos " + presos, falha].filter(Boolean).join("   ·   ");
  if (mudou("status", texto)) $("status").textContent = texto;
}

function pintarAviso() {
  const tarefa = ultimo && ultimo.tarefa;
  const texto = erroLocal || (tarefa && tarefa.aviso_contexto) || "";
  const aviso = $("aviso");
  aviso.hidden = !texto;
  aviso.textContent = texto;
}

function agrupar(trechos) {
  const grupos = [];
  for (const trecho of trechos) {
    let grupo = grupos.find((item) => item.arquivo === trecho.arquivo);
    if (!grupo) {
      grupo = { arquivo: trecho.arquivo, trechos: [] };
      grupos.push(grupo);
    }
    grupo.trechos.push(trecho);
  }
  return grupos;
}

function paragrafo(texto) {
  const p = document.createElement("p");
  p.className = "vazio";
  p.textContent = texto;
  return p;
}

function detalhe(titulo, corpo) {
  const el = document.createElement("details");
  const sumario = document.createElement("summary");
  sumario.textContent = titulo;
  const pre = document.createElement("pre");
  pre.textContent = corpo || "";
  el.append(sumario, pre);
  return el;
}

function botao(texto, aoClique, desativado, ghost) {
  const el = document.createElement("button");
  el.type = "button";
  el.textContent = texto;
  if (ghost) el.className = "ghost";
  el.disabled = !!desativado;
  if (aoClique) el.addEventListener("click", aoClique);
  return el;
}

function ligarDialogo(id, aoEnviar) {
  const dialogo = $(id);
  dialogo.querySelectorAll("[data-fechar]").forEach((botaoFechar) => {
    botaoFechar.addEventListener("click", () => dialogo.close());
  });
  dialogo.querySelector("form").addEventListener("submit", async (evento) => {
    evento.preventDefault();
    const erro = dialogo.querySelector(".erro-dlg");
    erro.textContent = "";
    try {
      await aoEnviar(dialogo);
      dialogo.close();
    } catch (exc) {
      erro.textContent = exc.message;
    }
  });
  return dialogo;
}

$("abrir-repo").addEventListener("click", () => $("dlg-repo").showModal());
$("nova-tarefa").addEventListener("click", () => {
  if (!ultimo || !ultimo.ativo) {
    erroLocal = "Abra um repositório antes.";
    pintarAviso();
    return;
  }
  $("dlg-tarefa").showModal();
});
$("abrir-ajustes").addEventListener("click", () => {
  preencherAjustes();
  $("dlg-ajustes").showModal();
});

ligarDialogo("dlg-repo", async () => {
  await enviar("/api/projetos", { caminho: $("caminho-repo").value });
  $("caminho-repo").value = "";
});

$("por-fila").addEventListener("click", async () => {
  const erro = $("dlg-tarefa").querySelector(".erro-dlg");
  erro.textContent = "";
  try {
    await criarTarefa(false);
    $("dlg-tarefa").close();
  } catch (exc) {
    erro.textContent = exc.message;
  }
});
ligarDialogo("dlg-tarefa", async () => {
  await criarTarefa(true);
});

async function criarTarefa(iniciar) {
  await enviar("/api/tarefas", {
    intencao: $("intencao").value,
    verificacao: $("verificacao").value,
    modo_plano: $("modo-plano").checked,
    iniciar,
  });
  $("intencao").value = "";
  $("verificacao").value = "";
  $("modo-plano").checked = false;
}

ligarDialogo("dlg-ajustes", async () => {
  await enviar("/api/ajustes", {
    modelo: $("ajuste-modelo").value,
    janela: Number($("ajuste-janela").value),
    endereco: $("ajuste-endereco").value,
  });
});

function preencherAjustes() {
  const dados = ultimo || {};
  const select = $("ajuste-modelo");
  const atual = (dados.ajustes && dados.ajustes.modelo) || "";
  select.replaceChildren();
  const modelos = dados.modelos || [];
  if (!modelos.length) {
    const opcao = document.createElement("option");
    opcao.value = atual;
    opcao.textContent = atual || "nenhum modelo";
    select.append(opcao);
  }
  for (const modelo of modelos) {
    const opcao = document.createElement("option");
    opcao.value = modelo.id;
    opcao.textContent = modelo.nome + (modelo.aceita_ferramentas ? "" : " · sem ferramentas");
    opcao.disabled = modelo.ferramentas_confirmadas && !modelo.aceita_ferramentas;
    if (modelo.id === atual) opcao.selected = true;
    select.append(opcao);
  }
  $("ajuste-janela").value = (dados.ajustes && dados.ajustes.janela) || 8192;
  $("ajuste-endereco").value = (dados.provedor && dados.provedor.endereco) || "";
}

$("composer").addEventListener("submit", (evento) => {
  evento.preventDefault();
  if (!ultimo || !ultimo.tarefa) return;
  const texto = $("mensagem").value;
  $("mensagem").value = "";
  enviar("/api/tarefas/" + ultimo.tarefa.id + "/mensagem", { texto });
});

$("mensagem").addEventListener("keydown", (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey) {
    evento.preventDefault();
    $("composer").requestSubmit();
  }
});

function salvarPermissoes() {
  if (!ultimo || !ultimo.tarefa) return;
  enviar("/api/tarefas/" + ultimo.tarefa.id + "/permissoes", {
    escrita: $("perm-escrita").value,
    comando: $("perm-comando").value,
  });
}

$("perm-escrita").addEventListener("change", salvarPermissoes);
$("perm-comando").addEventListener("change", salvarPermissoes);

$("aba-diff").addEventListener("click", () => {
  aba = "diff";
  if (ultimo) renderResultado(ultimo);
});
$("aba-teste").addEventListener("click", () => {
  aba = "teste";
  if (ultimo) renderResultado(ultimo);
});
$("alternar-arvore").addEventListener("click", () => {
  verArvore = !verArvore;
  assinaturaDiff = "";
  memoria.diff = "";
  atualizar();
});
$("conferir").addEventListener("click", () => {
  if (ultimo && ultimo.tarefa) enviar("/api/tarefas/" + ultimo.tarefa.id + "/conferir", {});
});

atualizar();
setInterval(atualizar, 800);
