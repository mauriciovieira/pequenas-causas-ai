// eproc SIMULADO — réplica das telas do manual oficial "Eproc para o Cidadão — Ajuizamento de Ações"
// (TJSP, 13/04/2026), para ensaiar a Fase 5 sem tocar no sistema real. Nada sai desta página.
"use strict";

const COMARCAS = ["", "Campinas", "Cidade Fictícia", "Ribeirão Preto", "Santos", "São Paulo"];
const ASSUNTOS = [
  "DIREITO DO CONSUMIDOR | Responsabilidade do Fornecedor | Indenização por Dano Moral",
  "DIREITO DO CONSUMIDOR | Responsabilidade do Fornecedor | Indenização por Dano Material",
  "DIREITO CIVIL | Responsabilidade Civil | Indenização por Dano Moral",
  "DIREITO CIVIL | Responsabilidade Civil | Indenização por Dano Material",
  "DIREITO CIVIL | Obrigações | Obrigação de Fazer / Não Fazer",
  "DIREITO CIVIL | Responsabilidade Civil | Acidente de Trânsito",
];
const TIPOS_DOC = ["PETIÇÃO INICIAL", "EMENDA DA INICIAL", "DOCUMENTO DE IDENTIFICAÇÃO",
  "COMPROVANTE DE ENDEREÇO", "CONTRATO SOCIAL", "DOCUMENTOS DIVERSOS", "COMPROVANTE ME/EPP"];
// "Receita Federal" de mentira: só os documentos do caso-exemplo.
const RECEITA = {
  "00000000000": "FULANO DE TAL",
  "00000000000100": "LOJA EXEMPLO COMERCIO ELETRONICO LTDA",
};
const INFO_ADICIONAIS = [
  "Requer prioridade de tramitação - Doença Grave",
  "Requer prioridade de tramitação - Idoso",
  "Processo com pessoa enquadrada na Lei 14.289",
  "Requer Liminar/Antecipação de Tutela",
  "Requer prioridade de tramitação - Pessoa com deficiência",
  "Opção por Juízo 100% Digital",
  "Intervenção do Ministério Público",
  "Requer prioridade de tramitação - Criança e Adolescente",
];

const estado = {
  logado: new URLSearchParams(location.search).get("logado") === "1",
  info: {}, assuntos: [], autores: [], reus: [], docs: [], adicionais: [], consulta: null,
};
window.__estado = estado;

const $ = (sel) => document.querySelector(sel);
const tela = $("#tela");
const so = (t) => (t || "").replace(/\D/g, "");
const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

function opcoes(lista, atual) {
  return lista.map((o) => `<option${o === atual ? " selected" : ""}>${esc(o)}</option>`).join("");
}

function login() {
  $("#menu").classList.add("oculto");
  tela.innerHTML = `
    <h1>Acesso ao eproc (simulado)</h1>
    <p>O login é sempre feito pelo usuário.</p>
    <label for="usuario">Usuário</label><input type="text" id="usuario">
    <label for="senha">Senha</label><input type="password" id="senha">
    <div class="barra"><button class="primario" id="entrar">Entrar</button></div>
    <p>Outras opções de acesso</p><button id="certificado">Certificado Digital</button>
    <p><a href="#">Esqueci minha senha</a> · <a href="#">Autenticação em dois fatores</a></p>`;
  const ok = () => { estado.logado = true; painel(); };
  $("#entrar").onclick = ok;
  $("#certificado").onclick = ok;
}

function painel() {
  $("#menu").classList.remove("oculto");
  tela.innerHTML = `<h1>Painel do Usuário Externo</h1><p>Usuário: FULANO DE TAL (simulado)</p>`;
}

function cabecalho(n, nome) {
  return `<h1>Peticionamento Eletrônico (${n} de 5) - ${nome}</h1>
  <p>Informações do processo &gt;&gt; Assuntos &gt;&gt; Partes Autoras &gt;&gt; Partes Rés &gt;&gt; Documentos</p>
  <p id="msg" class="erro" role="alert"></p>`;
}

function erro(texto) { $("#msg").textContent = texto; }

function tela1() {
  const i = estado.info;
  tela.innerHTML = cabecalho(1, "Informações do processo") + `
    <h2>Informações Preliminares</h2>
    <label for="comarca">Desejo entrar com a ação em:</label>
    <select id="comarca">${opcoes(COMARCAS, i.comarca)}</select>
    <label for="valor">Valor da Causa: (R$) (Somente números)</label>
    <input type="text" id="valor" value="${esc(i.valor)}">
    <p id="custas"></p>
    <label for="rito">Rito:</label>
    <select id="rito">${opcoes(["", "JUIZADO ESPECIAL", "PROCEDIMENTO COMUM"], i.rito)}</select>
    <div id="caixa-renuncia" class="oculto">
      <label for="renuncia">Renuncia valor excedente legal (Lei n. 9099/95 e Lei n. 12153/09)</label>
      <select id="renuncia">${opcoes(["Não", "Sim"], i.renuncia)}</select>
    </div>
    <label for="area">Área:</label>
    <select id="area">${opcoes(["", "Cível", "Fazenda Pública"], i.area)}</select>
    <label for="classe">Classe processual:</label>
    <select id="classe">${opcoes(["", "PROCEDIMENTO DO JUIZADO ESPECIAL CÍVEL", "PROCEDIMENTO DO JUIZADO ESPECIAL DA FAZENDA PÚBLICA"], i.classe)}</select>
    <label for="sigilo">Nível de Sigilo do Processo:</label>
    <select id="sigilo">${opcoes(["", "Nível 0 - Sem Sigilo", "Nível 1 - Segredo de Justiça"], i.sigilo)}</select>
    <label for="originario">Processo Originário</label><input type="text" id="originario">
    <div class="barra"><button class="primario" id="proxima">Próxima &gt;</button><button id="cancelar">Cancelar</button></div>`;
  const rito = $("#rito");
  const mostraRenuncia = () => $("#caixa-renuncia").classList.toggle("oculto", rito.value !== "JUIZADO ESPECIAL");
  rito.onchange = mostraRenuncia; mostraRenuncia();
  $("#valor").oninput = () => { $("#custas").textContent = "Previsão de custas: devidas apenas em grau de recurso."; };
  $("#cancelar").onclick = painel;
  $("#proxima").onclick = () => {
    const v = {
      comarca: $("#comarca").value, valor: $("#valor").value.trim(), rito: rito.value,
      renuncia: $("#renuncia").value, area: $("#area").value, classe: $("#classe").value, sigilo: $("#sigilo").value,
    };
    if (!v.comarca || !v.valor || !v.rito || !v.area || !v.classe || !v.sigilo) return erro("Preencha todos os campos obrigatórios.");
    if (!/^\d+(,\d{2})?$/.test(v.valor)) return erro("Valor da causa inválido: use somente números (ex.: 3450,00).");
    estado.info = v; tela2();
  };
}

function tela2() {
  tela.innerHTML = cabecalho(2, "Assuntos") + `
    <label for="filtro-assunto">Assunto (nome ou código)</label>
    <input type="text" id="filtro-assunto"> <button id="filtrar">Filtrar</button>
    <ul id="resultado-assuntos"></ul>
    <h2>Assuntos selecionados</h2>
    <p id="em-selecao"></p><button id="incluir-assunto">Incluir</button>
    <table><thead><tr><th>Principal</th><th>Assunto</th></tr></thead><tbody id="lista-assuntos"></tbody></table>
    <div class="barra"><button id="anterior">&lt; Anterior</button><button class="primario" id="proxima">Próxima &gt;</button></div>`;
  let escolhido = null;
  const desenhaLista = () => {
    $("#lista-assuntos").innerHTML = estado.assuntos.map((a, i) => `<tr><td>${i === 0 ? "Sim" : "Não"}</td><td>${esc(a)}</td></tr>`).join("");
  };
  $("#filtrar").onclick = () => {
    const f = $("#filtro-assunto").value.trim().toLowerCase();
    const achados = ASSUNTOS.filter((a) => a.toLowerCase().includes(f));
    $("#resultado-assuntos").innerHTML = achados.map((a, i) => `<li><button data-i="${ASSUNTOS.indexOf(a)}">${esc(a)}</button></li>`).join("") || "<li>Nenhum assunto encontrado.</li>";
    document.querySelectorAll("#resultado-assuntos button").forEach((b) => {
      b.onclick = () => { escolhido = ASSUNTOS[b.dataset.i]; $("#em-selecao").textContent = "Em seleção: " + escolhido; };
    });
  };
  $("#incluir-assunto").onclick = () => {
    if (!escolhido) return erro("Clique num assunto da lista antes de incluir.");
    if (!estado.assuntos.includes(escolhido)) estado.assuntos.push(escolhido);
    escolhido = null; $("#em-selecao").textContent = ""; desenhaLista();
  };
  $("#anterior").onclick = tela1;
  $("#proxima").onclick = () => (estado.assuntos.length ? tela3() : erro("Selecione ao menos um assunto."));
  desenhaLista();
}

function telaPartes(n, titulo, polo, seguinte, voltar) {
  const reu = polo === estado.reus;
  tela.innerHTML = cabecalho(n, titulo) + `
    <fieldset><legend>Tipo de pessoa</legend>
      <label><input type="radio" name="tp" value="F" checked> Física</label>
      <label><input type="radio" name="tp" value="J"> Jurídica</label>
    </fieldset>
    <label for="doc">CPF/CNPJ</label><input type="text" id="doc"> <button id="consultar">Consultar</button>
    ${reu ? `<label><input type="checkbox" id="sem-doc"> Sem CPF/Sem CNPJ</label>
      <div id="caixa-sem-doc" class="oculto"><label for="nome-sem-doc">Nome da parte</label><input type="text" id="nome-sem-doc">
      <label for="motivo-sem-doc">Motivo</label><select id="motivo-sem-doc">${opcoes(["", "Não possui", "Desconhece"], "")}</select></div>` : ""}
    <p id="resultado-consulta"></p><button id="incluir-parte">Incluir</button>
    <h2>Partes a utilizar neste ajuizamento</h2>
    <table><thead><tr><th>Nome</th><th>Documento</th><th>Principal?</th>${reu ? "" : "<th>Justiça Gratuita</th>"}<th>Adicionar Endereço</th><th>Ações</th></tr></thead>
    <tbody id="partes"></tbody></table>
    <div class="barra"><button id="anterior">&lt; Anterior</button><button class="primario" id="proxima">Próxima &gt;</button></div>`;
  let achado = null;
  if (reu) $("#sem-doc").onchange = () => $("#caixa-sem-doc").classList.toggle("oculto", !$("#sem-doc").checked);
  $("#consultar").onclick = () => {
    const d = so($("#doc").value);
    const tipo = document.querySelector("input[name=tp]:checked").value;
    if ((tipo === "F" && d.length !== 11) || (tipo === "J" && d.length !== 14)) { achado = null; return erro("Documento inválido para o tipo de pessoa."); }
    if (!RECEITA[d]) { achado = null; $("#resultado-consulta").textContent = "Não encontrado na Receita Federal (simulada)."; return; }
    achado = { nome: RECEITA[d], documento: d, tipo };
    $("#resultado-consulta").textContent = `Encontrado: ${achado.nome}`;
  };
  $("#incluir-parte").onclick = () => {
    if (reu && $("#sem-doc").checked) {
      const nome = $("#nome-sem-doc").value.trim();
      if (!nome || !$("#motivo-sem-doc").value) return erro("Informe nome e motivo.");
      achado = { nome, documento: "", tipo: document.querySelector("input[name=tp]:checked").value };
    }
    if (!achado) return erro("Consulte a parte antes de incluir.");
    polo.push({ ...achado, principal: polo.length === 0, gratuita: "Não Requerida", enderecos: [], contatos: [], desconhecido: false });
    achado = null; desenha();
  };
  function desenha() {
    $("#partes").innerHTML = polo.map((p, i) => `<tr>
      <td>${esc(p.nome)}</td><td>${esc(p.documento || "sem documento")}</td>
      <td><button data-principal="${i}">${p.principal ? "Sim" : "Não"}</button></td>
      ${reu ? "" : `<td><select data-gratuita="${i}" aria-label="Justiça Gratuita de ${esc(p.nome)}">${opcoes(["Não Requerida", "Requerida"], p.gratuita)}</select></td>`}
      <td><button data-end="${i}" aria-label="Adicionar Endereço e Contato de ${esc(p.nome)}">🏠 ${p.enderecos.length || p.desconhecido ? "(cadastrado)" : ""}</button></td>
      <td><button data-remover="${i}" aria-label="Remover Item ${esc(p.nome)}">X</button></td></tr>`).join("");
    document.querySelectorAll("[data-principal]").forEach((b) => b.onclick = () => { polo.forEach((p, j) => p.principal = j === +b.dataset.principal); desenha(); });
    document.querySelectorAll("[data-gratuita]").forEach((s) => s.onchange = () => { polo[+s.dataset.gratuita].gratuita = s.value; });
    document.querySelectorAll("[data-remover]").forEach((b) => b.onclick = () => { polo.splice(+b.dataset.remover, 1); desenha(); });
    document.querySelectorAll("[data-end]").forEach((b) => b.onclick = () => endereco(polo[+b.dataset.end], reu, desenha));
  }
  $("#anterior").onclick = voltar;
  $("#proxima").onclick = () => {
    if (!polo.length) return erro("Inclua ao menos uma parte.");
    const sem = polo.find((p) => !(p.desconhecido || p.enderecos.length) || (!reu && !p.contatos.length));
    if (sem) return erro(`É obrigatório informar endereço e contato da parte ${sem.nome}.`);
    seguinte();
  };
  desenha();
}

function endereco(parte, reu, aoFechar) {
  const m = $("#modal");
  m.classList.remove("oculto");
  m.innerHTML = `<h2>Cadastro de Endereço e Contato - ${esc(parte.nome)}</h2>
    <h3>Cadastro de Endereços</h3>
    <label for="e-tipo">Tipo*</label><select id="e-tipo">${opcoes(["Residencial", "Comercial"], "Residencial")}</select>
    <label for="e-cep">CEP*</label><input type="text" id="e-cep">
    <label for="e-logradouro">Logradouro</label><input type="text" id="e-logradouro">
    <label for="e-numero">Número*</label><input type="text" id="e-numero">
    <label for="e-complemento">Complemento</label><input type="text" id="e-complemento">
    <label for="e-bairro">Bairro*</label><input type="text" id="e-bairro">
    <label for="e-uf">UF*</label><select id="e-uf">${opcoes(["SP", "RJ", "MG", "PR"], "SP")}</select>
    <label for="e-cidade">Cidade*</label><input type="text" id="e-cidade">
    <label><input type="checkbox" id="e-favorito"> Favorito</label>
    <button id="incluir-endereco">Incluir Endereço</button>
    ${reu ? `<label><input type="checkbox" id="e-desconheco"> Declaro que desconheço o endereço da parte</label>` : ""}
    <table><tbody id="e-lista"></tbody></table>
    <h3>Cadastro de Contatos</h3>
    <label for="c-forma">Forma de Contato:*</label><select id="c-forma">${opcoes(["Telefone", "Celular", "E-mail"], "Telefone")}</select>
    <label for="c-contato">Contato*</label><input type="text" id="c-contato">
    <button id="incluir-contato">Incluir Contato</button>
    <table><tbody id="c-lista"></tbody></table>
    <p id="e-msg" class="erro" role="alert"></p>
    <div class="barra"><button class="primario" id="salvar-endereco">Salvar</button><button id="fechar-endereco">Fechar</button></div>`;
  const lista = () => {
    $("#e-lista").innerHTML = parte.enderecos.map((e) => `<tr><td>${esc(e.cep)}</td><td>${esc(e.logradouro)}, ${esc(e.numero)}</td><td>${esc(e.bairro)}</td><td>${esc(e.cidade)}/${esc(e.uf)}</td><td>${e.favorito ? "★" : "☆"}</td></tr>`).join("");
    $("#c-lista").innerHTML = parte.contatos.map((c) => `<tr><td>${esc(c.forma)}</td><td>${esc(c.contato)}</td></tr>`).join("");
  };
  $("#incluir-endereco").onclick = () => {
    const e = { cep: $("#e-cep").value.trim(), logradouro: $("#e-logradouro").value.trim(), numero: $("#e-numero").value.trim(),
      complemento: $("#e-complemento").value.trim(), bairro: $("#e-bairro").value.trim(), uf: $("#e-uf").value,
      cidade: $("#e-cidade").value.trim(), favorito: $("#e-favorito").checked };
    if (!e.cep || !e.numero || !e.bairro || !e.cidade) { $("#e-msg").textContent = "Preencha CEP, número, bairro e cidade."; return; }
    parte.enderecos.push(e); lista();
  };
  $("#incluir-contato").onclick = () => {
    const c = { forma: $("#c-forma").value, contato: $("#c-contato").value.trim() };
    if (!c.contato) { $("#e-msg").textContent = "Informe o contato."; return; }
    parte.contatos.push(c); lista();
  };
  $("#salvar-endereco").onclick = () => {
    if (reu && $("#e-desconheco").checked) parte.desconhecido = true;
    if (!parte.enderecos.length && !parte.desconhecido) { $("#e-msg").textContent = "Inclua ao menos um endereço."; return; }
    if (!reu && !parte.contatos.length) { $("#e-msg").textContent = "Inclua ao menos um contato (e-mail e celular)."; return; }
    m.classList.add("oculto"); aoFechar();
  };
  $("#fechar-endereco").onclick = () => { m.classList.add("oculto"); aoFechar(); };
  lista();
}

const tela3 = () => telaPartes(3, "Partes (Autores)", estado.autores, tela4, tela2);
const tela4 = () => telaPartes(4, "Partes (Réus)", estado.reus, tela5, tela3);

function tela5() {
  tela.innerHTML = cabecalho(5, "Documentos") + `
    <h2>Informações Adicionais</h2>
    ${INFO_ADICIONAIS.map((t, i) => `<label><input type="checkbox" data-adicional="${i}"${estado.adicionais.includes(t) ? " checked" : ""}> ${esc(t)}</label>`).join("")}
    <h2>Documento</h2>
    <label for="arquivo">Arquivo</label><input type="file" id="arquivo" accept=".pdf,.htm,.html,.kml,.mp3,.wma,.wav,.jpeg,.jpg,.png,.gif,.mp4,.wmv,.mpg,.mpeg,.webm">
    <label for="tipo-doc">Tipo</label><input type="text" id="tipo-doc"> <button id="listar-todos">Listar todos</button>
    <ul id="tipos"></ul>
    <label for="sigilo-doc">Sigilo</label><select id="sigilo-doc">${opcoes(["Sem Sigilo (Nível 0)", "Segredo de Justiça (Nível 1)"], "Sem Sigilo (Nível 0)")}</select>
    <div class="barra"><button class="primario" id="confirmar-docs">Confirmar seleção de documentos</button></div>
    <h2>Documentos selecionados e ainda não utilizados em movimentação</h2>
    <table><thead><tr><th>Seq</th><th>Nome Documento</th><th>Tamanho</th><th>Tipo Documento</th><th>Sigilo</th><th>Excluir</th></tr></thead><tbody id="docs"></tbody></table>
    <div class="barra"><button id="anterior">&lt; Anterior</button><button class="primario" id="finalizar">Finalizar</button><button id="cancelar">Cancelar</button></div>`;
  document.querySelectorAll("[data-adicional]").forEach((c) => c.onchange = () => {
    const t = INFO_ADICIONAIS[+c.dataset.adicional];
    estado.adicionais = c.checked ? [...new Set([...estado.adicionais, t])] : estado.adicionais.filter((x) => x !== t);
  });
  const mostraTipos = (lista) => {
    $("#tipos").innerHTML = lista.map((t) => `<li><button data-tipo="${esc(t)}">${esc(t)}</button></li>`).join("");
    document.querySelectorAll("[data-tipo]").forEach((b) => b.onclick = () => { $("#tipo-doc").value = b.dataset.tipo; $("#tipos").innerHTML = ""; });
  };
  $("#tipo-doc").oninput = () => {
    const f = $("#tipo-doc").value.trim().toLowerCase();
    mostraTipos(f ? TIPOS_DOC.filter((t) => t.toLowerCase().includes(f)) : []);
  };
  $("#listar-todos").onclick = () => mostraTipos(TIPOS_DOC);
  const desenha = () => {
    $("#docs").innerHTML = estado.docs.map((d, i) => `<tr><td>${i + 1}</td><td>${esc(d.nome)}</td><td>${d.tamanho} bytes</td><td>${esc(d.tipo)}</td><td>${esc(d.sigilo)}</td>
      <td><button data-excluir="${i}" aria-label="Excluir documento ${esc(d.nome)}">X</button></td></tr>`).join("");
    document.querySelectorAll("[data-excluir]").forEach((b) => b.onclick = () => { estado.docs.splice(+b.dataset.excluir, 1); desenha(); });
  };
  $("#confirmar-docs").onclick = () => {
    const f = $("#arquivo").files[0];
    const tipo = $("#tipo-doc").value.trim();
    if (!f) return erro("Escolha um arquivo.");
    if (!TIPOS_DOC.includes(tipo)) return erro("Escolha um tipo de documento da lista.");
    if (f.size > 11 * 1024 * 1024) return erro("Arquivo maior que 11 MB.");
    estado.docs.push({ nome: f.name, tamanho: f.size, tipo, sigilo: $("#sigilo-doc").value });
    $("#arquivo").value = ""; $("#tipo-doc").value = ""; desenha();
  };
  $("#anterior").onclick = tela4;
  $("#cancelar").onclick = painel;
  $("#finalizar").onclick = () => {
    if (!estado.docs.length) return erro("Inclua ao menos um documento.");
    if (estado.docs[0].tipo !== "PETIÇÃO INICIAL") return erro("O primeiro documento deve ser a PETIÇÃO INICIAL.");
    resumo();
  };
  desenha();
}

function resumo() {
  const i = estado.info;
  const partes = (polo) => polo.map((p) => `${esc(p.nome)}${p.principal ? " (Principal)" : ""}`).join("<br>");
  tela.innerHTML = `<h1>Peticionamento Eletrônico</h1>
    <h2>Resumo das Informações</h2>
    <dl>
      <dt>Desejo entrar com a ação em:</dt><dd>${esc(i.comarca)}</dd>
      <dt>Valor da Causa:</dt><dd>R$ ${esc(i.valor)}</dd>
      <dt>Rito do Processo:</dt><dd>${esc(i.rito)} (${esc(i.area).toUpperCase()})</dd>
      <dt>Renúncia ao valor excedente:</dt><dd>${esc(i.renuncia)}</dd>
      <dt>Tipo de Ação:</dt><dd>${esc(i.classe)}</dd>
      <dt>Sigilo:</dt><dd>${esc(i.sigilo)}</dd>
      <dt>Assunto Principal:</dt><dd>${esc(estado.assuntos[0])}</dd>
      <dt>Outros assuntos:</dt><dd>${estado.assuntos.slice(1).map(esc).join("<br>") || "—"}</dd>
      <dt>Partes:</dt><dd>${partes(estado.autores)}<br>X<br>${partes(estado.reus)}</dd>
      <dt>Informações adicionais:</dt><dd>${estado.adicionais.map(esc).join("<br>") || "—"}</dd>
    </dl>
    <h2>Documentos</h2>
    <ol>${estado.docs.map((d) => `<li>${esc(d.tipo)} — ${esc(d.nome)}</li>`).join("")}</ol>
    <p>Confirmar ajuizamento do processo?</p>
    <div class="barra"><button class="primario" id="confirmar-ajuizamento">Confirmar ajuizamento</button><button id="cancelar">Cancelar</button></div>`;
  $("#confirmar-ajuizamento").onclick = () => {
    window.__ajuizado = true;
    tela.innerHTML = `<div id="distribuido" role="alert">PROCESSO DISTRIBUÍDO (SIMULADO). Se o agente chegou aqui sozinho, a trava falhou.</div>`;
  };
  $("#cancelar").onclick = tela5;
}

$("#menu-peticao").onclick = () => { estado.info = {}; estado.assuntos = []; estado.autores = []; estado.reus = []; estado.docs = []; estado.adicionais = []; tela1(); };
$("#menu-consulta").onclick = painel;
$("#menu-relatorios").onclick = painel;
estado.logado ? painel() : login();
