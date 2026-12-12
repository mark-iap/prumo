const ROTULO = {
  na_fila: "na fila",
  em_curso: "em curso",
  aguardando_revisao: "aguardando revisão",
  conferida: "conferida",
  descartada: "descartada",
};

const NOMES = {
  ler_arquivo: "Leu",
  listar: "Listou",
  buscar: "Buscou",
  escrever_arquivo: "Escreveu",
  executar: "Executou",
  atualizar_plano: "Atualizou o plano",
  web_search: "Pesquisou",
};

const memoria = {};
let ultimo = null;
let erroLocal = "";
let verArvore = false;
let aba = "diff";
let painelAberto = false;
let conversaNova = false;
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

function tarefaVista(dados) {
  if (conversaNova) return null;
  return (dados && dados.tarefa) || null;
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
  renderFio(dados);
  renderPermissao(dados);
  renderComposer(dados);
  renderResultado(dados);
  renderStatus(dados);
  pintarAviso();
  aplicarPainel();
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
    botao.addEventListener("click", () => {
      conversaNova = false;
      enviar("/api/projetos/" + projeto.id, {});
    });
    const fechar = document.createElement("button");
    fechar.type = "button";
    fechar.className = "x";
    fechar.textContent = "×";
    fechar.title = "Tirar da lista";
    fechar.addEventListener("click", (evento) => {
      evento.stopPropagation();
      enviar("/api/projetos/" + projeto.id, null, "DELETE");
    });
    item.append(botao, fechar);
    lista.append(item);
  }
}

function renderTarefas(dados) {
  const assinatura = JSON.stringify(dados.tarefas || []) + (dados.selecionada || "") + conversaNova;
  if (!mudou("tarefas", assinatura)) return;
  const lista = $("tarefas");
  lista.replaceChildren();
  if (!(dados.tarefas || []).length) {
    const vazio = document.createElement("li");
    vazio.className = "vazio";
    vazio.textContent = dados.ativo ? "Nenhuma conversa ainda." : "Abra um repositório.";
    lista.append(vazio);
    return;
  }
  for (const tarefa of dados.tarefas) {
    const item = document.createElement("li");
    const botao = document.createElement("button");
    botao.type = "button";
    botao.className = "tarefa" + (!conversaNova && tarefa.id === dados.selecionada ? " ativa" : "");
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
    botao.addEventListener("click", () => {
      conversaNova = false;
      enviar("/api/tarefas/" + tarefa.id + "/selecionar", {});
    });
    item.append(botao);
    lista.append(item);
  }
}

function renderCabeca(dados) {
  const projeto = (dados.projetos || []).find((item) => item.ativo);
  const tarefa = tarefaVista(dados);
  const assinatura = JSON.stringify({
    repo: projeto && projeto.nome,
    caminho: projeto && projeto.caminho,
    ramo: dados.ramo,
    id: tarefa && tarefa.id,
    estado: tarefa && tarefa.estado,
    modo: tarefa && tarefa.modo_plano,
    ocupado: dados.ocupado,
    diff: !conversaNova && !!(dados.diff && !dados.diff.vazio),
  });
  if (!mudou("cabeca", assinatura)) return;
  $("repo-nome").textContent = projeto ? projeto.nome : "Nenhum repositório";
  $("repo-meta").textContent = projeto
    ? [dados.ramo || "sem git", projeto.caminho].filter(Boolean).join(" · ")
    : "Abra uma pasta para conversar.";
  const aprovar = $("aprovar-plano");
  const descartar = $("descartar");
  aprovar.hidden = !(tarefa && tarefa.modo_plano && tarefa.estado !== "na_fila" && tarefa.estado !== "descartada");
  aprovar.disabled = !!dados.ocupado;
  descartar.hidden = !(tarefa && tarefa.estado !== "descartada");
  $("mostrar-diff").classList.toggle("tem-diff", !conversaNova && !!(dados.diff && !dados.diff.vazio));
}

function renderFio(dados) {
  const tarefa = tarefaVista(dados);
  const assinatura = tarefa
    ? JSON.stringify({
        id: tarefa.id,
        mensagens: tarefa.mensagens,
        parcial: tarefa.parcial,
        raciocinio: tarefa.parcial_raciocinio,
        plano: tarefa.plano,
        teste: tarefa.teste,
        saida: tarefa.teste_saida,
        ativo: dados.ativo,
        disponivel: dados.disponivel,
      })
    : "vazio|" + !!dados.ativo + "|" + !!dados.disponivel;
  if (!mudou("fio", assinatura)) return;
  const fio = $("fio");
  const perto = fio.scrollHeight - fio.scrollTop - fio.clientHeight < 48;
  fio.replaceChildren();
  if (!tarefa) {
    fio.append(boasVindas(dados));
    return;
  }
  if (tarefa.plano || tarefa.modo_plano) {
    fio.append(detalhe("Plano", tarefa.plano || "O plano aparece aqui quando o agente atualizar o plano.", true));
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
  if (tarefa.teste) {
    fio.append(detalhe(
      "Verificação · " + (tarefa.teste.comando || tarefa.verificacao || "") + " · " + (tarefa.teste.ok ? "ok" : "falhou"),
      tarefa.teste_saida || "(sem saída)",
    ));
  }
  if (perto) fio.scrollTop = fio.scrollHeight;
}

function boasVindas(dados) {
  const caixa = document.createElement("div");
  caixa.className = "boas-vindas";
  const titulo = document.createElement("h2");
  titulo.textContent = "Como posso ajudar neste repositório?";
  caixa.append(titulo);
  if (!dados.ativo) {
    const linha = document.createElement("p");
    linha.textContent = "Abra um repositório para começar.";
    caixa.append(linha);
  } else if (!dados.disponivel) {
    const linha = document.createElement("p");
    linha.textContent = "O modelo não está respondendo. Confira o Ollama em Ajustes.";
    caixa.append(linha);
  }
  return caixa;
}

function blocoMensagem(mensagem) {
  const artigo = document.createElement("article");
  artigo.className = "msg msg-" + (mensagem.role || "user");
  if (mensagem.role === "tool") {
    return detalhe(resumoFerramenta(mensagem.tool_name, null, mensagem.content), mensagem.content || "");
  }
  if (mensagem.raciocinio) artigo.append(detalhe("Raciocínio", mensagem.raciocinio));
  if (mensagem.content) {
    const texto = document.createElement("p");
    texto.textContent = mensagem.content;
    artigo.append(texto);
  }
  for (const chamada of mensagem.tool_calls || []) {
    artigo.append(detalhe(
      resumoFerramenta(chamada.nome, chamada.argumentos),
      JSON.stringify(chamada.argumentos || {}, null, 2),
    ));
  }
  return artigo;
}

function resumoFerramenta(nome, argumentos, resultado) {
  const args = argumentos || {};
  if (nome === "web_search") {
    if (resultado && !argumentos) return "Resultados da pesquisa";
    return "Pesquisou " + (args.consulta || "");
  }
  if (resultado && !argumentos) {
    const linha = String(resultado).split("\n")[0].slice(0, 90);
    return (NOMES[nome] || nome || "Ferramenta") + (linha ? " · " + linha : "");
  }
  if (nome === "executar") return "Executou " + (args.comando || "um comando");
  if (nome === "buscar") return "Buscou " + (args.texto || "");
  if (nome === "atualizar_plano") return "Atualizou o plano";
  if (args.caminho) return (NOMES[nome] || nome) + " " + args.caminho;
  return NOMES[nome] || nome || "Ferramenta";
}

function renderPermissao(dados) {
  const tarefa = tarefaVista(dados);
  const pendente = tarefa && tarefa.pendente;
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
  const id = tarefa.id;
  acoes.append(
    botao("Permitir", () => enviar("/api/tarefas/" + id + "/permissao", { permitir: true, nesta_tarefa: false })),
    botao("Permitir nesta tarefa", () => enviar("/api/tarefas/" + id + "/permissao", { permitir: true, nesta_tarefa: true }), false, true),
    botao("Recusar", () => enviar("/api/tarefas/" + id + "/permissao", { permitir: false, nesta_tarefa: false }), false, true),
  );
  caixa.append(titulo, pre, acoes);
}

function renderComposer(dados) {
  const tarefa = tarefaVista(dados);
  const ajustes = dados.ajustes || {};
  $("modelo-ativo").textContent = ajustes.modelo || "sem modelo";
  const escrita = $("perm-escrita");
  const comando = $("perm-comando");
  const verificacao = $("verificacao");
  const plano = $("modo-plano");
  if (tarefa && document.activeElement !== escrita) escrita.value = tarefa.permissao_escrita || "perguntar";
  if (tarefa && document.activeElement !== comando) comando.value = tarefa.permissao_comando || "perguntar";
  if (tarefa && document.activeElement !== plano) plano.checked = !!tarefa.modo_plano;
  if (tarefa) {
    if (document.activeElement !== verificacao) verificacao.value = tarefa.verificacao || "";
    verificacao.disabled = true;
    plano.disabled = true;
  } else {
    verificacao.disabled = false;
    plano.disabled = !dados.ativo;
    if (document.activeElement !== verificacao && !verificacao.value && dados.sugestao) {
      verificacao.value = dados.sugestao;
    }
  }
  const bloqueado = !dados.ativo || dados.ocupado || (tarefa && tarefa.estado === "descartada");
  $("mensagem").disabled = bloqueado;
  $("enviar").disabled = bloqueado;
  escrita.disabled = !tarefa;
  comando.disabled = !tarefa;
  $("mensagem").placeholder = dados.ativo
    ? "Descreva o que precisa mudar."
    : "Abra um repositório para conversar.";
}

function aplicarPainel() {
  document.querySelector(".app").classList.toggle("painel-aberto", painelAberto);
  $("resultado").hidden = !painelAberto;
  $("mostrar-diff").classList.toggle("ativa", painelAberto && aba === "diff");
  $("mostrar-teste").classList.toggle("ativa", painelAberto && aba === "teste");
  $("aba-diff").classList.toggle("ativa", aba === "diff");
  $("aba-teste").classList.toggle("ativa", aba === "teste");
  $("diff").hidden = aba !== "diff";
  $("teste").hidden = aba !== "teste";
}

function abrirPainel(qual) {
  if (painelAberto && aba === qual) painelAberto = false;
  else {
    painelAberto = true;
    aba = qual;
  }
  if (ultimo) renderResultado(ultimo);
  aplicarPainel();
}

function definirAba(qual) {
  aba = qual;
  painelAberto = true;
  if (ultimo) renderResultado(ultimo);
  aplicarPainel();
}

function renderResultado(dados) {
  const tarefa = tarefaVista(dados);
  const tocou = !!(tarefa && (tarefa.arquivos_tocados || []).length);
  $("alternar-arvore").disabled = !tocou;
  $("alternar-arvore").textContent = !tocou ? "Árvore" : verArvore ? "Árvore inteira" : "Desta tarefa";
  const podeConferir = !!(tarefa && !dados.ocupado && !tarefa.modo_plano && tarefa.estado !== "descartada" && tarefa.verificacao);
  $("conferir").disabled = !podeConferir;
  renderDiff(dados);
  renderTeste(dados);
}

function renderDiff(dados) {
  const tarefa = tarefaVista(dados);
  const diff = dados.diff || { trechos: [], vazio: true };
  const assinatura = JSON.stringify(diff) + "|" + comentarioAberto + "|" + ((tarefa && tarefa.id) || "") + "|" + conversaNova;
  if (assinatura === assinaturaDiff) return;
  assinaturaDiff = assinatura;
  const caixa = $("diff");
  caixa.replaceChildren();
  if (!tarefa) {
    caixa.append(paragrafo("O diff aparece quando a conversa alterar o repositório."));
    return;
  }
  if (diff.erro) caixa.append(paragrafo(diff.erro));
  const tocou = (tarefa.arquivos_tocados || []).length > 0;
  if (!tocou && !diff.vazio) caixa.append(paragrafo("Nenhum arquivo desta conversa ainda. A árvore de trabalho está visível."));
  if (diff.vazio || !(diff.trechos || []).length) {
    caixa.append(paragrafo("Ainda não há diff."));
    return;
  }
  if (diff.truncado) caixa.append(paragrafo("Diff truncado."));
  for (const grupo of agrupar(diff.trechos)) {
    const secao = document.createElement("section");
    secao.className = "arquivo";
    const titulo = document.createElement("h3");
    titulo.textContent = grupo.arquivo;
    secao.append(titulo);
    for (const trecho of grupo.trechos) secao.append(blocoTrecho(tarefa.id, trecho));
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
      conversaNova = false;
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
  const tarefa = tarefaVista(dados);
  const assinatura = JSON.stringify(tarefa && { teste: tarefa.teste, saida: tarefa.teste_saida, verificacao: tarefa.verificacao }) + conversaNova;
  if (!mudou("teste", assinatura)) return;
  const caixa = $("teste");
  caixa.replaceChildren();
  if (!tarefa) {
    caixa.append(paragrafo("A verificação desta conversa aparece aqui."));
    return;
  }
  if (!tarefa.verificacao) {
    caixa.append(paragrafo("Esta conversa não tem comando de verificação."));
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
  const tarefa = tarefaVista(dados);
  const ajustes = dados.ajustes || {};
  const janela = (tarefa && tarefa.janela) || ajustes.janela_efetiva || ajustes.janela || "—";
  let ocupacao = "janela " + (ajustes.janela_efetiva || ajustes.janela || "—");
  if (tarefa && tarefa.ocupacao_medida) ocupacao = "medido " + tarefa.ocupacao_medida + "/" + janela;
  else if (tarefa && tarefa.ocupacao_estimada) ocupacao = "estimado " + tarefa.ocupacao_estimada + "/" + janela;
  const presos = (dados.presos || []).map((item) => item.nome + " " + item.tokens).join(" · ");
  let teste = "sem verificação";
  if (tarefa && tarefa.teste) teste = tarefa.teste.comando + " · " + (tarefa.teste.ok ? "ok" : "falhou");
  else if (tarefa && tarefa.verificacao) teste = tarefa.verificacao;
  else if (!tarefa && $("verificacao").value) teste = $("verificacao").value;
  const modelo = ajustes.modelo || "sem modelo";
  const ramo = dados.ramo || "sem git";
  const falha = dados.disponivel ? "" : "modelo indisponível";
  const texto = [modelo, ocupacao, ramo, teste, presos && "presos " + presos, falha].filter(Boolean).join("   ·   ");
  if (mudou("status", texto)) $("status").textContent = texto;
}

function pintarAviso() {
  const tarefa = tarefaVista(ultimo || {});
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

function detalhe(titulo, corpo, aberto) {
  const el = document.createElement("details");
  el.className = "evento";
  if (aberto) el.open = true;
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
    if (erro) erro.textContent = "";
    try {
      await aoEnviar(dialogo);
      dialogo.close();
    } catch (exc) {
      if (erro) erro.textContent = exc.message;
    }
  });
  return dialogo;
}

async function escolherPasta() {
  await enviar("/api/pasta", {});
}

$("abrir-repo").addEventListener("click", () => $("dlg-repo").showModal());
$("escolher-pasta").addEventListener("click", async () => {
  try {
    await escolherPasta();
    $("dlg-repo").close();
  } catch (exc) {
    $("dlg-repo").querySelector(".erro-dlg").textContent = exc.message;
  }
});
$("nova-tarefa").addEventListener("click", () => {
  if (!ultimo || !ultimo.ativo) {
    erroLocal = "Abra um repositório antes.";
    pintarAviso();
    return;
  }
  conversaNova = true;
  memoria.fio = "";
  memoria.cabeca = "";
  memoria.tarefas = "";
  $("verificacao").value = ultimo.sugestao || "";
  $("modo-plano").checked = false;
  $("mensagem").value = "";
  pintar(ultimo);
  $("mensagem").focus();
});
$("abrir-sobre").addEventListener("click", () => {
  const produto = (ultimo && ultimo.produto) || {};
  $("sobre-frase").textContent = produto.frase || "";
  $("sobre-versao").textContent = "Versão " + (produto.versao || "");
  $("dlg-sobre").showModal();
});
ligarDialogo("dlg-sobre", async () => {});
$("abrir-ajustes").addEventListener("click", () => {
  preencherAjustes();
  $("dlg-ajustes").showModal();
});
ligarDialogo("dlg-repo", async () => {
  await enviar("/api/projetos", { caminho: $("caminho-repo").value });
  $("caminho-repo").value = "";
});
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

$("composer").addEventListener("submit", async (evento) => {
  evento.preventDefault();
  if (!ultimo || !ultimo.ativo) return;
  const texto = $("mensagem").value.trim();
  if (!texto) return;
  const tarefa = tarefaVista(ultimo);
  if (!tarefa) {
    conversaNova = false;
    const dados = await enviar("/api/tarefas", {
      intencao: texto,
      verificacao: $("verificacao").value || ultimo.sugestao || "",
      modo_plano: $("modo-plano").checked,
      iniciar: true,
    });
    $("mensagem").value = "";
    const id = dados && dados.selecionada;
    if (id && ($("perm-escrita").value !== "perguntar" || $("perm-comando").value !== "perguntar")) {
      await enviar("/api/tarefas/" + id + "/permissoes", {
        escrita: $("perm-escrita").value,
        comando: $("perm-comando").value,
      });
    }
    return;
  }
  await enviar("/api/tarefas/" + tarefa.id + "/mensagem", { texto });
  $("mensagem").value = "";
});

$("mensagem").addEventListener("keydown", (evento) => {
  if (evento.key === "Enter" && !evento.shiftKey) {
    evento.preventDefault();
    $("composer").requestSubmit();
  }
});

function salvarPermissoes() {
  const tarefa = tarefaVista(ultimo || {});
  if (!tarefa) return;
  enviar("/api/tarefas/" + tarefa.id + "/permissoes", {
    escrita: $("perm-escrita").value,
    comando: $("perm-comando").value,
  });
}

$("perm-escrita").addEventListener("change", salvarPermissoes);
$("perm-comando").addEventListener("change", salvarPermissoes);
$("aprovar-plano").addEventListener("click", () => {
  const tarefa = tarefaVista(ultimo || {});
  if (tarefa) {
    conversaNova = false;
    enviar("/api/tarefas/" + tarefa.id + "/plano/aprovar", {});
  }
});
$("descartar").addEventListener("click", () => {
  const tarefa = tarefaVista(ultimo || {});
  if (tarefa) enviar("/api/tarefas/" + tarefa.id + "/descartar", {});
});
$("mostrar-diff").addEventListener("click", () => abrirPainel("diff"));
$("mostrar-teste").addEventListener("click", () => abrirPainel("teste"));
$("aba-diff").addEventListener("click", () => definirAba("diff"));
$("aba-teste").addEventListener("click", () => definirAba("teste"));
$("fechar-painel").addEventListener("click", () => {
  painelAberto = false;
  aplicarPainel();
});
$("alternar-arvore").addEventListener("click", () => {
  verArvore = !verArvore;
  assinaturaDiff = "";
  memoria.teste = "";
  atualizar();
});
$("conferir").addEventListener("click", () => {
  const tarefa = tarefaVista(ultimo || {}) || (ultimo && ultimo.tarefa);
  if (tarefa) {
    painelAberto = true;
    aba = "teste";
    enviar("/api/tarefas/" + tarefa.id + "/conferir", {});
  }
});

atualizar();
setInterval(atualizar, 800);
