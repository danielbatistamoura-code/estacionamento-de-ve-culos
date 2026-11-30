import uuid
from datetime import datetime
from flask import Flask, render_template, request, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///flashpark.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

# ============================================================
# MODELOS DO BANCO DE DADOS (SQLite)
# ============================================================

class Cliente(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(100), nullable=False)
    telefone = db.Column(db.String(25), nullable=False)
    cpf = db.Column(db.String(14), unique=True, nullable=True)
    plano = db.Column(db.String(20), default='Avulso')  # Avulso, Mensalista, VIP
    data_cadastro = db.Column(db.String(30), nullable=False)
    placas = db.relationship('PlacaAutorizada', backref='cliente', lazy=True, cascade="all, delete-orphan")

class VeiculoPatio(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    vaga = db.Column(db.Integer, unique=True, nullable=False)
    placa = db.Column(db.String(10), unique=True, nullable=False)
    modelo = db.Column(db.String(50), nullable=False)
    categoria = db.Column(db.String(5), nullable=False)  # "1" Passeio, "2" Moto, "3" Utilitário
    entrada = db.Column(db.String(30), nullable=False)  # ISO String

class PlacaAutorizada(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    placa = db.Column(db.String(10), unique=True, nullable=False)
    modelo = db.Column(db.String(50), nullable=True)
    cliente_id = db.Column(db.Integer, db.ForeignKey('cliente.id'), nullable=True)

class HistoricoPagamento(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    placa = db.Column(db.String(10), nullable=False)
    modelo = db.Column(db.String(50), nullable=False)
    categoria = db.Column(db.String(5), nullable=False)
    entrada = db.Column(db.String(30), nullable=False)
    saida = db.Column(db.String(30), nullable=False)
    tempo = db.Column(db.String(30), nullable=False)
    valor = db.Column(db.Float, nullable=False)

with app.app_context():
    db.create_all()

# ============================================================
# ROTAS DA API
# ============================================================

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/state', methods=['GET'])
def get_state():
    veiculos = VeiculoPatio.query.all()
    placas = PlacaAutorizada.query.all()
    clientes = Cliente.query.order_by(Cliente.nome.asc()).all()
    historicos = HistoricoPagamento.query.order_by(HistoricoPagamento.id.desc()).all()

    faturamento_total = sum(h.valor for h in historicos)

    return jsonify({
        "token": str(uuid.uuid4()),
        "faturamento": round(faturamento_total, 2),
        "patios": [
            {
                "id": v.id,
                "vaga": v.vaga,
                "placa": v.placa,
                "modelo": v.modelo,
                "categoria": v.categoria,
                "entrada": v.entrada
            } for v in veiculos
        ],
        "placasAutorizadas": [
            {
                "placa": p.placa,
                "modelo": p.modelo or "",
                "cliente": p.cliente.nome if p.cliente else None,
                "plano": p.cliente.plano if p.cliente else "Avulso"
            } for p in placas
        ],
        "clientes": [
            {
                "id": c.id,
                "nome": c.nome,
                "telefone": c.telefone,
                "cpf": c.cpf or "Não informado",
                "plano": c.plano,
                "placas": [{"placa": p.placa, "modelo": p.modelo or ""} for p in c.placas]
            } for c in clientes
        ],
        "historico": [
            {
                "placa": h.placa,
                "modelo": h.modelo,
                "categoria": h.categoria,
                "entrada": h.entrada,
                "saida": h.saida,
                "tempo": h.tempo,
                "valor": h.valor
            } for h in historicos
        ]
    })

# --- ROTAS DE CLIENTES ---

@app.route('/api/clientes', methods=['POST'])
def add_cliente():
    data = request.json
    nome = data.get('nome', '').strip()
    telefone = data.get('telefone', '').strip()
    cpf = data.get('cpf', '').strip() or None
    plano = data.get('plano', 'Avulso').strip()
    placa = data.get('placa', '').replace('-', '').strip().upper()
    modelo = data.get('modelo', '').strip()

    if not nome or not telefone:
        return jsonify({"erro": "Nome e telefone são obrigatórios."}), 400

    if cpf and Cliente.query.filter_by(cpf=cpf).first():
        return jsonify({"erro": "Já existe um cliente cadastrado com este CPF."}), 400

    if placa and PlacaAutorizada.query.filter_by(placa=placa).first():
        return jsonify({"erro": f"A placa {placa} já está vinculada a outro cadastro."}), 400

    novo_cliente = Cliente(
        nome=nome,
        telefone=telefone,
        cpf=cpf,
        plano=plano,
        data_cadastro=datetime.now().isoformat()
    )
    db.session.add(novo_cliente)
    db.session.flush()  # Obtém o ID do cliente antes do commit

    if placa:
        nova_placa = PlacaAutorizada(
            placa=placa,
            modelo=modelo,
            cliente_id=novo_cliente.id
        )
        db.session.add(nova_placa)

    db.session.commit()
    return jsonify({"mensagem": f"Cliente {nome} cadastrado com sucesso!"})

@app.route('/api/clientes/<int:cliente_id>/placa', methods=['POST'])
def add_placa_cliente(cliente_id):
    cliente = Cliente.query.get(cliente_id)
    if not cliente:
        return jsonify({"erro": "Cliente não encontrado."}), 404

    data = request.json
    placa = data.get('placa', '').replace('-', '').strip().upper()
    modelo = data.get('modelo', '').strip()

    if not placa:
        return jsonify({"erro": "Informe uma placa válida."}), 400

    if PlacaAutorizada.query.filter_by(placa=placa).first():
        return jsonify({"erro": "Esta placa já está autorizada no sistema."}), 400

    nova_placa = PlacaAutorizada(placa=placa, modelo=modelo, cliente_id=cliente.id)
    db.session.add(nova_placa)
    db.session.commit()
    return jsonify({"mensagem": f"Placa {placa} vinculada a {cliente.nome}!"})

@app.route('/api/clientes/<int:cliente_id>', methods=['DELETE'])
def remove_cliente(cliente_id):
    cliente = Cliente.query.get(cliente_id)
    if not cliente:
        return jsonify({"erro": "Cliente não encontrado."}), 404

    db.session.delete(cliente)
    db.session.commit()
    return jsonify({"mensagem": "Cliente e placas vinculadas removidos."})

# --- ROTAS DE PLACAS E PÁTIO ---

@app.route('/api/placas', methods=['POST'])
def add_placa():
    data = request.json
    placa = data.get('placa', '').strip().upper()
    if not placa:
        return jsonify({"erro": "Placa inválida"}), 400

    if PlacaAutorizada.query.filter_by(placa=placa).first():
        return jsonify({"erro": "Placa já está autorizada"}), 400

    nova = PlacaAutorizada(placa=placa)
    db.session.add(nova)
    db.session.commit()
    return jsonify({"mensagem": "Placa autorizada com sucesso!"})

@app.route('/api/placas/<placa>', methods=['DELETE'])
def remove_placa(placa):
    placa = placa.strip().upper()
    registro = PlacaAutorizada.query.filter_by(placa=placa).first()
    if not registro:
        return jsonify({"erro": "Placa não encontrada"}), 404

    db.session.delete(registro)
    db.session.commit()
    return jsonify({"mensagem": "Placa removida."})

@app.route('/api/placas/limpar', methods=['DELETE'])
def limpar_placas():
    PlacaAutorizada.query.delete()
    db.session.commit()
    return jsonify({"mensagem": "Todas as placas autorizadas foram removidas."})

@app.route('/api/importar-luxo', methods=['POST'])
def importar_luxo():
    carros = request.json.get('carros', [])
    adicionados = 0
    for c in carros:
        placa = c['placa'].replace('-', '').upper()
        if not PlacaAutorizada.query.filter_by(placa=placa).first():
            db.session.add(PlacaAutorizada(placa=placa, modelo=c.get('modelo', '')))
            adicionados += 1
    db.session.commit()
    return jsonify({"adicionados": adicionados})

@app.route('/api/entrada', methods=['POST'])
def registrar_entrada():
    data = request.json
    placa = data.get('placa', '').upper()
    modelo = data.get('modelo', '').strip()
    categoria = str(data.get('categoria', '1'))

    autorizada = PlacaAutorizada.query.filter_by(placa=placa).first()
    if not autorizada:
        return jsonify({"erro": "Placa não autorizada! Cadastre o cliente ou autorize a placa antes."}), 403

    if VeiculoPatio.query.filter_by(placa=placa).first():
        return jsonify({"erro": "Este veículo já está estacionado no pátio."}), 400

    # Se o usuário não digitou o modelo na entrada, usa o modelo salvo no cadastro
    if not modelo or modelo == 'Veículo':
        modelo = autorizada.modelo or 'Não informado'

    vagas_ocupadas = {v.vaga for v in VeiculoPatio.query.all()}
    intervalo = range(31, 41) if categoria == "2" else range(1, 31)

    vaga_livre = next((v for v in intervalo if v not in vagas_ocupadas), None)
    if not vaga_livre:
        return jsonify({"erro": "Não há vagas disponíveis para esta categoria."}), 400

    novo_veiculo = VeiculoPatio(
        vaga=vaga_livre,
        placa=placa,
        modelo=modelo,
        categoria=categoria,
        entrada=datetime.now().isoformat()
    )
    db.session.add(novo_veiculo)
    db.session.commit()
    return jsonify({"mensagem": f"Entrada registrada na vaga #{vaga_livre}!"})

@app.route('/api/checkout', methods=['POST'])
def registrar_checkout():
    data = request.json
    vaga = data.get('vaga')
    valor = float(data.get('valor', 0))
    tempo = data.get('tempo', '0 min')

    veiculo = VeiculoPatio.query.filter_by(vaga=vaga).first()
    if not veiculo:
        return jsonify({"erro": "Veículo não encontrado na vaga."}), 404

    registro_historico = HistoricoPagamento(
        placa=veiculo.placa,
        modelo=veiculo.modelo,
        categoria=veiculo.categoria,
        entrada=veiculo.entrada,
        saida=datetime.now().isoformat(),
        tempo=tempo,
        valor=valor
    )

    db.session.add(registro_historico)
    db.session.delete(veiculo)
    db.session.commit()
    return jsonify({"mensagem": "Checkout concluído e pagamento registrado!"})

if __name__ == '__main__':
    app.run(debug=True, port=5000)