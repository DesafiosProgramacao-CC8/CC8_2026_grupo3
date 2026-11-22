#Interface do chat geral e privado, em modo de prévia local.
import tkinter as tk
import threading
from datetime import datetime
from conexao import ErroConexao
from protocolo_cliente import criar_mensagem
from componentes import BotaoArredondado, CampoArredondado, retangulo_arredondado

CORES = {"fundo": "#F3EFE8", "painel": "#FFFAF4", "verde": "#4D563D",
         "caramelo": "#A67C52", "hover": "#8C6C55", "borda": "#DDD4C8",
         "texto": "#27251F", "secundario": "#666057", "branco": "#FFFFFF",
         "areia": "#F0E8DD", "selecao": "#E8DDCB", "cabecalho": "#E9DCCB"}


class PainelArredondado(tk.Frame):
    #Desenha um painel de cantos arredondados sem bordas pretas.
    def __init__(self, mestre, cor, raio=16, margem=12, **kwargs):
        super().__init__(mestre, bg=CORES["painel"], **kwargs)
        self.cor, self.raio, self.margem = cor, raio, margem
        self.fundo = tk.Canvas(self, bg=CORES["painel"], highlightthickness=0, bd=0)
        self.fundo.pack(fill="both", expand=True)
        self.interior = tk.Frame(self.fundo, bg=cor)
        self.janela = self.fundo.create_window(margem, margem, anchor="nw", window=self.interior)
        self.fundo.bind("<Configure>", self.redesenhar)

    def redesenhar(self, evento):
        largura, altura = evento.width, evento.height
        r = min(self.raio, largura // 2, altura // 2)
        self.fundo.delete("fundo")
        pontos = [r, 0, largura-r, 0, largura, 0, largura, r,
                  largura, altura-r, largura, altura, largura-r, altura,
                  r, altura, 0, altura, 0, altura-r, 0, r, 0, 0]
        self.fundo.create_polygon(pontos, smooth=True, splinesteps=16,
                                  fill=self.cor, outline="", tags="fundo")
        self.fundo.tag_lower("fundo")
        self.fundo.coords(self.janela, self.margem, self.margem)
        self.fundo.itemconfigure(self.janela, width=max(1, largura-2*self.margem),
                                height=max(1, altura-2*self.margem))


class TelaChat(tk.Frame):
    def __init__(self, mestre, voltar, aplicacao=None):
        super().__init__(mestre, bg=CORES["painel"])
        self.voltar = voltar
        self.aplicacao = aplicacao
        self.ativo = False
        self.consultando = False
        self.historico_carregado = set()
        self._consulta_agendada = False
        self.tipo = "geral"
        self.remetente = tk.StringVar()
        self.destinatario = tk.StringVar()
        self.destinatario.trace_add("write", lambda *_: self.atualizar_lista() if hasattr(self, "lista_conversas") else None)
        self.busca = tk.StringVar()
        self.aviso = tk.StringVar(value="")
        self.enviando = False
        self.conversas = {}
        #Apelidos conhecidos, para exibir o nome no lugar do ID.
        self.apelidos = {}
        #Dados da lista de conversas, no estilo dos contatos recentes.
        self.ultima_conversa = {}
        self.nao_lidas = set()
        self.historico_verificado = set()
        self._dono_contatos = None
        self.mensagens_vistas = set()
        #Cópia local da geral, no formato (remetente, texto, data, hora, minuto).
        self.historico_geral = []
        self._atualizando_contatos = False
        self.montar()

    def botao(self, pai, texto, comando, cor=None):
        return BotaoArredondado(pai, texto, comando, cor=cor or CORES["caramelo"],
                                 fundo=CORES["areia"], width=94)

    def montar(self):
        #A navegação superior pertence ao interface.py.
        corpo = tk.Frame(self, bg=CORES["painel"])
        corpo.pack(fill="both", expand=True, padx=14, pady=(8, 10))
        painel_lateral = PainelArredondado(corpo, CORES["areia"], width=240)
        painel_lateral.pack(side="left", fill="y", padx=(0, 12))
        painel_lateral.pack_propagate(False)
        lateral = painel_lateral.interior
        tk.Label(lateral, text="Conversas", bg=CORES["areia"], fg=CORES["verde"],
                 font=("Helvetica Neue", 16, "bold")).pack(anchor="w", padx=14, pady=(16, 12))

        abas = tk.Frame(lateral, bg=CORES["areia"])
        abas.pack(fill="x", padx=10, pady=(0, 10))
        self.aba_geral = self.botao(abas, "Geral", lambda: self.selecionar("geral"))
        self.aba_privada = self.botao(abas, "Privada", lambda: self.selecionar("privada"), CORES["selecao"])
        self.aba_geral.pack(side="left", fill="x", expand=True, padx=(0, 4))
        self.aba_privada.pack(side="left", fill="x", expand=True, padx=(4, 0))

        busca_container = tk.Frame(lateral, bg=CORES["areia"])
        busca_container.pack(fill="x", padx=10, pady=(0, 10))
        campo_busca = CampoArredondado(busca_container, variavel=self.busca,
                                       fundo=CORES["areia"], prefixo="⌕")
        campo_busca.pack(fill="x", expand=True)
        self.campo_busca = campo_busca.entrada
        campo_busca.definir_dica("Buscar conversa...")
        self.busca.trace_add("write", lambda *_: self.atualizar_lista())
        #Mensagem discreta apenas quando a pesquisa não encontra conversas.
        self.aviso_busca = tk.Label(lateral, text="", bg=CORES["areia"],
                                    fg=CORES["secundario"], font=("Helvetica Neue", 10))
        self.aviso_busca.pack(fill="x", padx=10)
        self.lista_conversas = tk.Frame(lateral, bg=CORES["areia"])
        self.lista_conversas.pack(fill="x", padx=10, pady=(5, 0))

        principal = tk.Frame(corpo, bg=CORES["painel"])
        principal.pack(side="left", fill="both", expand=True)
        painel_cabecalho = PainelArredondado(principal, CORES["cabecalho"], margem=14, height=78)
        painel_cabecalho.pack(fill="x", pady=(0, 10))
        painel_cabecalho.pack_propagate(False)
        cabecalho = painel_cabecalho.interior
        self.titulo = tk.Label(cabecalho, text="Conversa geral", bg=CORES["cabecalho"],
                               fg=CORES["verde"], font=("Helvetica Neue", 15, "bold"))
        self.titulo.pack(anchor="w")
        self.subtitulo = tk.Label(cabecalho, text="Todos os usuários", bg=CORES["cabecalho"],
                                  fg=CORES["secundario"], font=("Helvetica Neue", 10))
        self.subtitulo.pack(anchor="w", pady=(3, 0))
        #Área de mensagens com fundo suave e cantos arredondados.
        painel_mensagens = PainelArredondado(principal, "#F5EFE7", margem=14)
        painel_mensagens.pack(fill="both", expand=True)
        self.area_mensagens = tk.Text(
            painel_mensagens.interior, bg="#F5EFE7", fg=CORES["texto"],
            relief="flat", bd=0, highlightthickness=0, wrap="word",
            font=("Helvetica Neue", 11), padx=12, pady=12,
            insertbackground=CORES["texto"]
        )
        self.area_mensagens.pack(fill="both", expand=True)
        self.area_mensagens.insert("end", "")
        self.area_mensagens.configure(state="disabled")

        rodape = tk.Frame(principal, bg=CORES["painel"], pady=10)
        rodape.pack(fill="x")
        ids = tk.Frame(rodape, bg=CORES["painel"])
        ids.pack(fill="x", pady=(0, 8))
        tk.Label(ids, text="Meu ID:", bg=CORES["painel"], fg=CORES["secundario"]).pack(side="left")
        campo_id = CampoArredondado(ids, variavel=self.remetente, fundo=CORES["painel"], largura=90)
        campo_id.pack(side="left", padx=(8, 15), ipadx=0)
        campo_id.definir_dica("Digite seu ID...")
        self.label_destino = tk.Label(ids, text="ID destinatário:", bg=CORES["painel"], fg=CORES["secundario"])
        self.campo_destino = CampoArredondado(ids, variavel=self.destinatario,
                                               fundo=CORES["painel"], largura=150)
        self.campo_destino.definir_dica("Digite o ID...")
        linha = tk.Frame(rodape, bg=CORES["painel"])
        linha.pack(fill="x")
        campo_mensagem = CampoArredondado(linha, fundo=CORES["painel"])
        campo_mensagem.pack(side="left", fill="x", expand=True, padx=(0, 10))
        self.entrada = campo_mensagem.entrada
        #Envia a mensagem com Enter.
        self.entrada.bind("<Return>", lambda evento: (self.preparar(), "break")[1])
        #A dica fica sobre o campo e nunca entra na mensagem.
        campo_mensagem.definir_dica("Digite sua mensagem...")
        self.botao(linha, "Enviar", self.preparar).pack(side="right", padx=(0, 2))
        tk.Label(self, textvariable=self.aviso, bg=CORES["painel"], fg=CORES["secundario"],
                 font=("Helvetica Neue", 10), wraplength=650).pack(pady=(0, 8))
        self.selecionar("geral")

    def atualizar_lista(self):
        #Mostra os contatos com conversa, do mais recente para o mais antigo.
        termo = self.busca.get().strip().lower()
        for filho in self.lista_conversas.winfo_children():
            filho.destroy()
        contatos = [(uid, nome) for uid, nome in self.conversas.items()
                    if not termo or termo in nome.lower() or termo in str(uid)]
        contatos.sort(key=lambda item: self.ultima_conversa.get(item[0], (0,)), reverse=True)
        if not self.conversas and not termo:
            tk.Label(self.lista_conversas, text="Suas conversas privadas aparecerão aqui.",
                     bg=CORES["areia"], fg=CORES["secundario"], font=("Helvetica Neue", 10),
                     wraplength=190, justify="left").pack(anchor="w", padx=4, pady=4)
        for uid, nome in contatos:
            #Destaca a conversa aberta e alinha o contato à esquerda.
            ativo = str(uid) == self.destinatario.get().strip()
            cor = "#B58C68" if ativo else CORES["selecao"]
            botao = tk.Canvas(self.lista_conversas, height=36, bg=CORES["areia"],
                              highlightthickness=0, bd=0, cursor="hand2")
            botao.pack(fill="x", pady=3)
            def desenhar(evento, canvas=botao, texto=f"{nome} (ID {uid})",
                        selecionado=ativo, fundo=cor, nova=uid in self.nao_lidas):
                canvas.delete("all")
                retangulo_arredondado(canvas, 1, 1, evento.width - 1, evento.height - 1,
                                     10, fill=fundo, outline="")
                if selecionado:
                    canvas.create_text(13, evento.height / 2, text="│", anchor="w",
                                       fill="#FFFFFF", font=("Helvetica Neue", 12, "bold"))
                canvas.create_text(29 if selecionado else 16, evento.height / 2,
                                   text=texto, anchor="w",
                                   fill="#FFFFFF" if selecionado else CORES["verde"],
                                   font=("Helvetica Neue", 11, "bold"))
                if nova and not selecionado:
                    #Marca conversas com mensagens não lidas.
                    y = evento.height / 2
                    canvas.create_oval(evento.width - 20, y - 4, evento.width - 12, y + 4,
                                       fill=CORES["caramelo"], outline="")
            botao.bind("<Configure>", desenhar)
            botao.bind("<Button-1>", lambda _evento, i=uid: self.abrir_conversa(i))
        encontrou = bool(contatos) or (self.tipo == "geral" and "conversa geral".find(termo) >= 0)
        self.aviso_busca.configure(text="Nenhuma conversa encontrada." if termo and not encontrou else "")

    def abrir_conversa(self, uid):
        #Seleciona o destinatário sem exigir a digitação do ID.
        if self.tipo != "privada":
            self.selecionar("privada")
        self.nao_lidas.discard(uid)
        self.destinatario.set(str(uid))
        self.historico_carregado.discard((self.aplicacao.conexao.id_usuario, str(uid)))
        self.mensagens_vistas.clear()
        self.area_mensagens.configure(state="normal")
        self.area_mensagens.delete("1.0", "end")
        self.area_mensagens.configure(state="disabled")
        self.consultar()

    def consultar_contatos(self):
        #Descobre remetentes de mensagens privadas não lidas.
        if self._atualizando_contatos or not self.ativo or not self.aplicacao.conexao.id_usuario:
            return
        self._atualizando_contatos = True
        app = self.aplicacao
        usuario = app.conexao.id_usuario
        #Limpa as conversas quando outro usuário faz login.
        if self._dono_contatos != usuario:
            self._dono_contatos = usuario
            self.conversas.clear()
            self.ultima_conversa.clear()
            self.nao_lidas.clear()
            self.historico_verificado.clear()
            self.historico_geral = []
            self.apelidos.clear()
        verificados = set(self.historico_verificado)
        def tarefa():
            codigo, campos = app.conexao.requisitar(128, usuario)
            if codigo != 129:
                raise ErroConexao("Resposta inesperada ao consultar conversas.")
            ids = {int(uid) for uid in campos if uid.isdigit() and int(uid) != usuario}
            codigo, amigos = app.conexao.requisitar(64, usuario, 1)
            if codigo != 65:
                raise ErroConexao("Resposta inesperada ao consultar amigos.")
            nomes = {int(amigos[i]): amigos[i+1] for i in range(0, len(amigos), 2)}
            #Consulta o histórico de cada amigo uma única vez por login.
            com_historico = {}
            for uid in nomes:
                if uid in verificados:
                    continue
                codigo, mensagens = app.conexao.requisitar(4096, usuario, uid)
                if codigo != 4097:
                    raise ErroConexao("Resposta inesperada ao consultar histórico.")
                if len(mensagens) >= 5:
                    com_historico[uid] = self._momento(mensagens[-4], mensagens[-3], mensagens[-2])
            return ids, nomes, com_historico
        def concluir(resposta, erro):
            self._atualizando_contatos = False
            if erro or usuario != app.conexao.id_usuario:
                return
            ids, nomes, com_historico = resposta
            self.apelidos.update(nomes)
            self.historico_verificado.update(nomes)
            for uid, momento in com_historico.items():
                self.conversas[uid] = nomes[uid]
                self._registrar_conversa(uid, momento)
            self.nao_lidas = set(ids)
            for uid in ids:
                self.conversas[uid] = nomes.get(uid, f"Usuário {uid}")
                self._registrar_conversa(uid)
            for uid in list(self.conversas):
                if uid in nomes:
                    self.conversas[uid] = nomes[uid]
            self.atualizar_lista()
        self.executar_rede(tarefa, concluir)

    @staticmethod
    def _momento(data, hora, minuto):
        #Converte data e horário do protocolo em uma chave de ordenação.
        try:
            dia, mes, ano = (int(parte) for parte in data.split("/"))
            return (ano, mes, dia, int(hora), int(minuto))
        except ValueError:
            return (0,)

    def _registrar_conversa(self, uid, momento=None):
        #Guarda o horário mais recente de cada conversa.
        if momento is None:
            agora = datetime.now()
            momento = (agora.year, agora.month, agora.day, agora.hour, agora.minute)
        if momento > self.ultima_conversa.get(uid, (0,)):
            self.ultima_conversa[uid] = momento

    def selecionar(self, tipo):
        #Atualiza as abas sem recriar a janela.
        self.tipo = tipo
        for item, selecionado in ((self.aba_geral, tipo == "geral"), (self.aba_privada, tipo == "privada")):
            item.definir_cor(CORES["caramelo"] if selecionado else CORES["selecao"])
        self.area_mensagens.configure(state="normal")
        self.area_mensagens.delete("1.0", "end")
        self.area_mensagens.insert("end", "")
        self.area_mensagens.configure(state="disabled")
        #Redesenha a conversa ao voltar para a aba.
        self.mensagens_vistas.clear()
        self.historico_carregado.clear()
        if tipo == "geral":
            self.mostrar_mensagens([campo for grupo in self.historico_geral for campo in grupo])
        self.titulo.configure(text="Conversa geral" if tipo == "geral" else "Conversa privada")
        self.subtitulo.configure(text="Todos os usuários" if tipo == "geral" else "Conversa individual")
        if tipo == "privada":
            self.label_destino.pack(side="left")
            self.campo_destino.pack(side="left", padx=8)
        else:
            self.label_destino.pack_forget()
            self.campo_destino.pack_forget()
        self.busca.set("")
        self.aviso.set("")
        self.atualizar_lista()
        if self.ativo:
            self.iniciar_consulta()

    def preparar(self):
        if self.enviando:
            return
        #Prepara o comando sem transmitir mensagens ao servidor.
        destino = self.destinatario.get().strip() if self.tipo == "privada" else ""
        mensagem = self.entrada.get().strip()
        if not self.aplicacao or not self.aplicacao.conexao.id_usuario:
            self.aviso.set("Faça login antes de enviar mensagens.")
            return
        origem = str(self.aplicacao.conexao.id_usuario)
        if self.tipo == "privada" and (not destino.isdigit() or int(destino) <= 0):
            self.aviso.set("Informe um ID de destinatário positivo.")
            return
        if not mensagem:
            self.aviso.set("Digite uma mensagem antes de enviar.")
            return
        try:
            criar_mensagem(2048, origem, destino, mensagem)
        except (ValueError, TypeError) as erro:
            self.aviso.set(f"Mensagem inválida: {erro}")
            return
        self.enviar(destino, mensagem)

    def executar_rede(self, tarefa, concluir):
        #Executa as requisicoes sem bloquear a interface.
        def trabalho():
            try:
                resposta, erro = tarefa(), None
            except (ErroConexao, OSError, ValueError) as falha:
                resposta, erro = None, str(falha)
            try:
                self.after(0, lambda: concluir(resposta, erro))
            except RuntimeError:
                pass
        threading.Thread(target=trabalho, daemon=True).start()

    def enviar(self, destino, mensagem):
        #O campo segue ativo; o estado disabled escurece o fundo no macOS.
        self.enviando = True
        app = self.aplicacao
        usuario = app.conexao.id_usuario
        def tarefa():
            codigo, _ = app.conexao.requisitar(2048, usuario, destino, mensagem)
            if codigo != 2049:
                raise ErroConexao("O servidor não confirmou o envio.")
        def concluir(_, erro):
            self.enviando = False
            if erro:
                self.aviso.set("Falha no envio: " + erro)
                return
            #Não apaga uma mensagem nova escrita durante a requisição.
            if self.entrada.get().strip() == mensagem:
                self.entrada.delete(0, "end")
            if destino:
                uid = int(destino)
                self.conversas.setdefault(uid, f"Usuário {uid}")
                self._registrar_conversa(uid)
                self.atualizar_lista()
            self.aviso.set("Mensagem enviada.")
            self.consultar()
        self.executar_rede(tarefa, concluir)

    def _nome(self, remetente):
        #Mostra o apelido; sem ele, identifica o usuário pelo ID.
        if remetente.isdigit() and int(remetente) in self.apelidos:
            return self.apelidos[int(remetente)]
        return f"Usuário {remetente}"

    def mostrar_mensagens(self, campos, historico=False):
        #Exibe as mensagens na ordem definida pelo protocolo.
        if not campos:
            return
        self.area_mensagens.configure(state="normal")
        if not self.area_mensagens.get("1.0", "end").strip():
            self.area_mensagens.delete("1.0", "end")
        for indice in range(0, len(campos), 5):
            grupo = campos[indice:indice + 5]
            if historico:
                remetente, data, hora, minuto, texto = grupo
            else:
                remetente, texto, data, hora, minuto = grupo
            #Evita repetir a mesma linha recebida no histórico e na consulta.
            chave = (remetente, data, hora, minuto, texto)
            if chave in self.mensagens_vistas:
                continue
            self.mensagens_vistas.add(chave)
            self.area_mensagens.insert("end", f"[{data} {hora.zfill(2)}:{minuto.zfill(2)}] {self._nome(remetente)}: {texto}\n")
        self.area_mensagens.see("end")
        self.area_mensagens.configure(state="disabled")

    def iniciar_consulta(self):
        if not self.ativo or not self.aplicacao.conexao.id_usuario:
            return
        self.remetente.set(str(self.aplicacao.conexao.id_usuario))
        self.consultar_contatos()
        if not self.consultando and not self._consulta_agendada:
            self.consultar()

    def consultar(self):
        if not self.ativo or self.consultando or not self.aplicacao.conexao.id_usuario:
            return
        destino = self.destinatario.get().strip() if self.tipo == "privada" else ""
        if self.tipo == "privada" and (not destino.isdigit() or int(destino) <= 0):
            self.agendar_consulta()
            return
        self.consultando = True
        app = self.aplicacao
        usuario = app.conexao.id_usuario
        chave = (usuario, destino)
        #O histórico é pedido na primeira consulta, inclusive da geral.
        historico = chave not in self.historico_carregado
        conhecidos = set(self.apelidos)
        def tarefa():
            codigo, campos = app.conexao.requisitar(4096 if historico else 1024, usuario, destino)
            if codigo != (4097 if historico else 1025):
                raise ErroConexao("Resposta inesperada ao consultar mensagens.")
            #Busca no perfil público o apelido de remetentes ainda desconhecidos.
            novos = {}
            for remetente in campos[0::5]:
                if not remetente.isdigit() or int(remetente) in conhecidos | set(novos):
                    continue
                try:
                    codigo, perfil = app.conexao.requisitar(8192, remetente)
                except ErroConexao:
                    if not app.conexao.conectado:
                        raise
                    continue
                if codigo == 8193 and len(perfil) >= 3:
                    novos[int(remetente)] = perfil[2]
            return campos, novos
        def concluir(resposta, erro):
            self.consultando = False
            campos = []
            if not erro:
                campos, novos = resposta
                self.apelidos.update(novos)
            if erro:
                self.aviso.set("Falha na consulta: " + erro)
            elif usuario == app.conexao.id_usuario and not destino:
                #Guarda a geral mesmo se a aba mudou durante a consulta.
                self._guardar_geral(campos, historico)
            if not erro and usuario == app.conexao.id_usuario and self.ativo:
                atual = self.destinatario.get().strip() if self.tipo == "privada" else ""
                #Evita mostrar a geral dentro da aba privada.
                if atual == destino and (destino or self.tipo == "geral"):
                    if historico:
                        self.historico_carregado.add(chave)
                    self.mostrar_mensagens(campos, historico)
                    #Leva a conversa aberta ao topo quando chegam mensagens.
                    if destino and campos:
                        grupo = campos[-5:]
                        data, hora, minuto = (grupo[1:4] if historico else grupo[2:5])
                        uid = int(destino)
                        if uid in self.conversas:
                            self._registrar_conversa(uid, self._momento(data, hora, minuto))
                            self.atualizar_lista()
            self.agendar_consulta()
        self.executar_rede(tarefa, concluir)

    def _guardar_geral(self, campos, historico):
        #Junta o histórico do servidor com as mensagens novas, sem repetir.
        grupos = []
        for indice in range(0, len(campos), 5):
            grupo = campos[indice:indice + 5]
            if historico:
                remetente, data, hora, minuto, texto = grupo
                grupo = [remetente, texto, data, hora, minuto]
            grupos.append(tuple(grupo))
        if historico:
            recebidos = set(grupos)
            grupos += [grupo for grupo in self.historico_geral if grupo not in recebidos]
            self.historico_geral = grupos
        else:
            existentes = set(self.historico_geral)
            self.historico_geral += [grupo for grupo in grupos if grupo not in existentes]
        del self.historico_geral[:-500]

    def agendar_consulta(self):
        if not self.ativo or self._consulta_agendada:
            return
        self._consulta_agendada = True
        def repetir():
            self._consulta_agendada = False
            self.iniciar_consulta()
        self.after(3000, repetir)
