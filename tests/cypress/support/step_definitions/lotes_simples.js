import { When, Then } from 'cypress-cucumber-preprocessor/steps'

function autenticar(perfil) {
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
	expect(typeof usuario === 'string' && usuario.length > 0, 'credencial de ' + perfil + ' configurada').to.eq(true)
	return cy.autenticar_login(usuario, Cypress.env('senha'))
}

const inexistente = '00000000-0000-0000-0000-000000000000/'
const uuidRegex = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

function validarLote(lote) {
	expect(lote.uuid).to.match(uuidRegex)
	expect(lote.nome).to.be.a('string').and.not.be.empty
	expect(lote.contratos_do_lote).to.be.an('array')
	expect(lote.tipo_gestao).to.be.a('string')
	expect(lote).to.include.all.keys('diretoria_regional', 'terceirizada', 'tipo_gestao')
}

When('consulto lotes simples com perfil {string}', function (perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes_simples({ qs: { limit: 2 } })).then((response) => { this.response = response })
})
Then('lotes simples retorna listagem paginada valida', function () {
	expect(this.response.status).to.eq(200)
	expect(this.response.body).to.include.all.keys('count', 'next', 'previous', 'results')
	expect(this.response.body.count).to.be.a('number').and.at.least(0)
	expect(this.response.body.results).to.be.an('array')
	expect(this.response.body.results).to.have.length(Math.min(2, this.response.body.count))
	this.response.body.results.forEach(validarLote)
})
When('consulto detalhe de lote simples existente com perfil {string}', function (perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes_simples({ qs: { limit: 1 } })).then((response) => {
		expect(response.status).to.eq(200)
		expect(response.body.results).not.to.be.empty
		this.uuidLote = response.body.results[0].uuid
		return cy.executar_lotes_simples({ caminho: this.uuidLote + '/' })
	}).then((response) => { this.response = response })
})
Then('o detalhe de lote simples corresponde ao UUID solicitado', function () {
	expect(this.response.status).to.eq(200)
	validarLote(this.response.body)
	expect(this.response.body.uuid).to.eq(this.uuidLote)
})
When('executo {string} em lote simples inexistente com perfil {string}', function (method, perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes_simples({ method, caminho: inexistente, body: ['PUT', 'PATCH'].includes(method) ? {} : undefined })).then((response) => { this.response = response })
})
Then('lotes simples retorna status {int}', function (status) {
	expect(this.response.status).to.eq(status)
	if ([401, 403].includes(status)) expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})
When('cadastro lote simples sem campos obrigatorios com perfil {string}', function (perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes_simples({ method: 'POST', body: {} })).then((response) => { this.response = response })
})
Then('lotes simples informa os campos obrigatorios', function () {
	expect(this.response.status).to.eq(400)
	for (const campo of ['diretoria_regional', 'tipo_gestao', 'terceirizada', 'contratos_do_lote']) expect(this.response.body[campo], campo).to.be.an('array').and.not.be.empty
})
When('consulto lotes simples com autenticacao {string}', function (acesso) {
	cy.clearCookies()
	return cy.executar_lotes_simples({ token: acesso === 'ausente' ? null : 'token-invalido', qs: { limit: 1 } }).then((response) => { this.response = response })
})

When('filtro lotes simples por {string} com valor {string}', function (campo, valor) {
	this.campoLote = campo
	return autenticar('MEDICAO').then(() => cy.executar_lotes_simples({ qs: { limit: 2, [campo]: valor } })).then((response) => { this.response = response })
})
Then('lotes simples retorna lista vazia', function () {
	expect(this.response.status).to.eq(200)
	expect(this.response.body.count).to.eq(0)
	expect(this.response.body.results).to.deep.eq([])
})
Then('lotes simples informa filtro UUID invalido', function () {
	expect(this.response.status).to.eq(400)
	expect(this.response.body[this.campoLote]).to.be.an('array').and.not.be.empty
})
When('filtro lotes simples pelo campo existente {string}', function (campo) {
	this.campoLote = campo
	return autenticar('MEDICAO').then(() => cy.executar_lotes_simples({ qs: { limit: 1 } })).then((response) => {
		expect(response.status).to.eq(200)
		expect(response.body.results).not.to.be.empty
		const lote = response.body.results[0]
		const valores = { uuid: lote.uuid, diretoria_regional__uuid: lote.diretoria_regional.uuid, terceirizada__uuid: lote.terceirizada.uuid, contratos_do_lote__edital__uuid: lote.contratos_do_lote[0].edital }
		this.valorLote = valores[campo]
		expect(this.valorLote).to.match(uuidRegex)
		return cy.executar_lotes_simples({ qs: { limit: 2, [campo]: this.valorLote } })
	}).then((response) => { this.response = response })
})
Then('lotes simples respeita o filtro existente', function () {
	expect(this.response.status).to.eq(200)
	expect(this.response.body.results).to.be.an('array').and.not.be.empty
	this.response.body.results.forEach((lote) => {
		validarLote(lote)
		if (this.campoLote === 'uuid') expect(lote.uuid).to.eq(this.valorLote)
		if (this.campoLote === 'diretoria_regional__uuid') expect(lote.diretoria_regional.uuid).to.eq(this.valorLote)
		if (this.campoLote === 'terceirizada__uuid') expect(lote.terceirizada.uuid).to.eq(this.valorLote)
		if (this.campoLote === 'contratos_do_lote__edital__uuid') expect(lote.contratos_do_lote.some((contrato) => contrato.edital === this.valorLote)).to.eq(true)
	})
})
