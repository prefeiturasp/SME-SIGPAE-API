import { When, Then } from 'cypress-cucumber-preprocessor/steps'

const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function consultar(contexto, opcoes) {
	return cy.executar_layouts_de_embalagem(opcoes).then((response) => { contexto.response = response })
}

function validarLayout(layout) {
	expect(layout).to.include.all.keys('uuid', 'numero_ficha_tecnica', 'pregao_chamada_publica', 'nome_produto', 'status', 'criado_em', 'programa')
	expect(layout.uuid).to.match(uuidRegex)
	expect(layout.status).to.be.a('string').and.not.be.empty
}

When('executo {string} em layouts de embalagem na rota {string} com perfil {string}', function (method, rota, perfil) {
	this.rotaLayoutPerfil = rota
	this.perfilLayout = perfil
	return autenticarLayouts(perfil).then(() => consultar(this, {
		method, caminho: rota === 'principal' ? '' : rota,
		qs: { page: 1, page_size: 2, limit: 2 },
		body: ['POST', 'PUT', 'PATCH'].includes(method) ? {} : undefined,
	}))
})

Then('layouts de embalagem retorna status {int}', function (status) {
	expect(this.response.status).to.eq(status)
	if ([401, 403].includes(status)) expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})

Then('layouts de embalagem valida o retorno para o perfil', function () {
	if (this.response.status === 400) {
		expect(this.response.body.ficha_tecnica).to.be.an('array').and.not.be.empty
		return
	}
	if (this.response.status !== 200) return
	const body = this.response.body
	if (this.rotaLayoutPerfil === 'principal') {
		expect(body).to.include.all.keys('count', 'next', 'previous', 'results')
		expect(body.count).to.be.a('number').and.at.least(0)
		expect(body.results).to.be.an('array').and.have.length.at.most(2)
		body.results.forEach(validarLayout)
	} else if (this.rotaLayoutPerfil === 'dashboard/') {
		expect(body.results).to.be.an('array').and.have.length(3)
		body.results.forEach((card) => {
			expect(card).to.include.all.keys('status', 'dados')
			expect(['ENVIADO_PARA_ANALISE', 'APROVADO', 'SOLICITADO_CORRECAO']).to.include(card.status)
			expect(card.dados).to.be.an('array').and.have.length.at.most(2)
			card.dados.forEach((item) => expect(item.uuid).to.match(uuidRegex))
		})
	}
})

When('executo {string} em layouts de embalagem na rota {string} com acesso {string}', function (method, rota, acesso) {
	cy.clearCookies()
	return consultar(this, {
		method, caminho: rota === 'principal' ? '' : rota,
		token: acesso === 'ausente' ? null : 'token-invalido',
		body: ['POST', 'PUT', 'PATCH'].includes(method) ? {} : undefined,
	})
})

When('consulto detalhe de layout de embalagem existente com perfil {string}', function (perfil) {
	return autenticarLayouts(perfil).then(() => cy.executar_layouts_de_embalagem({ qs: { page_size: 1 } })).then((response) => {
		expect(response.status).to.eq(200)
		expect(response.body.results, 'layout existente em QA').to.be.an('array').and.not.be.empty
		this.layoutReferencia = response.body.results[0]
		return consultar(this, { caminho: this.layoutReferencia.uuid + '/' })
	})
})

Then('o detalhe do layout de embalagem corresponde a listagem', function () {
	validarLayout(this.response.body)
	expect(this.response.body.uuid).to.eq(this.layoutReferencia.uuid)
	expect(this.response.body).to.include.all.keys('tipos_de_embalagens', 'observacoes', 'nome_empresa', 'logs', 'primeira_analise')
	expect(this.response.body.tipos_de_embalagens).to.be.an('array')
	expect(this.response.body.logs).to.be.an('array')
})

When('filtro layouts de embalagem por {string} igual a {string} com perfil {string}', function (campo, valor, perfil) {
	return autenticarLayouts(perfil).then(() => consultar(this, { qs: { [campo]: valor, page_size: 2 } }))
})

Then('o filtro de layouts de embalagem retorna lista vazia', function () {
	expect(this.response.body.count).to.eq(0)
	expect(this.response.body.results).to.deep.eq([])
})

Then('layouts de embalagem informa status de filtro invalido', function () {
	expect(this.response.body.status).to.be.an('array').and.not.be.empty
})

When('consulto ver mais do dashboard de layouts com perfil {string}', function (perfil) {
	return autenticarLayouts(perfil).then(() => consultar(this, { caminho: 'dashboard/', qs: { status: 'ENVIADO_PARA_ANALISE', limit: 2, offset: 0 } }))
})

Then('o dashboard de layouts retorna o status solicitado', function () {
	expect(this.response.body.results).to.include.all.keys('status', 'total', 'dados')
	expect(this.response.body.results.status).to.deep.eq(['ENVIADO_PARA_ANALISE'])
	expect(this.response.body.results.total).to.be.a('number').and.at.least(0)
	expect(this.response.body.results.dados).to.be.an('array').and.have.length.at.most(2)
})

function autenticarLayouts(perfil) {
	const usuarios = {
		COORDENADOR_LOGISTICA: 'usuario_coordenador_logistica',
		COORDENADOR_CODAE_DILOG_LOGISTICA: 'usuario_coordenador_codae_dilog_logistica',
		COORDENADOR_SUPERVISAO_NUTRICAO: 'usuario_coordenador_supervisao_nutricao',
		DILOG_CRONOGRAMA: 'usuario_dilog_cronograma', DILOG_QUALIDADE: 'usuario_dilog_qualidade',
		ABASTECIMENTO: 'usuario_abastecimento', DIRETOR_UE: 'usuario_diretor_ue',
		CODAE: 'usuario_codae', GPCODAE: 'usuario_gpcodae', DRE: 'usuario_dre',
		CLASSIFICACOES_DIETA: 'usuario_classificacoes_dieta', USUARIO_ESCOLA_CEI_ADMIN: 'usuario_escola_cei_admin',
		MEDICAO: 'usuario_medicao', DISTRIBUIDOR: 'usuario_distribuidor',
		EMEF: 'usuario_emef', CEMEI: 'usuario_cemei', CEI: 'usuario_cei', CCI: 'usuario_cci',
		DILOG_DIRETORIA: 'usuario_dilog_diretoria', ADMINISTRADOR_EMPRESA: 'usuario_administrador_empresa',
	}
	expect(Object.hasOwn(usuarios, perfil), 'perfil ' + perfil + ' esta mapeado').to.eq(true)
	const usuario = Cypress.env(usuarios[perfil])
	expect(typeof usuario === 'string' && usuario.length > 0, 'credencial de ' + perfil).to.eq(true)
	return cy.autenticar_login(usuario, Cypress.env('senha'))
}
