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
	expect(lote.escolas).to.be.an('array')
	expect(lote.subprefeituras).to.be.an('array')
	expect(lote).to.include.all.keys('diretoria_regional', 'terceirizada', 'tipo_gestao')
}

When('consulto lotes com perfil {string}', function (perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes({ qs: { limit: 2 } })).then((response) => { this.response = response })
})
Then('lotes retorna listagem paginada valida', function () {
	expect(this.response.status).to.eq(200)
	expect(this.response.body).to.include.all.keys('count', 'next', 'previous', 'results')
	expect(this.response.body.count).to.be.a('number').and.at.least(1)
	expect(this.response.body.results).to.be.an('array').and.not.be.empty
	expect(this.response.body.results).to.have.length.at.most(2)
	this.response.body.results.forEach(validarLote)
})
When('consulto detalhe de lote existente com perfil {string}', function (perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes({ qs: { limit: 1 } })).then((response) => {
		expect(response.status).to.eq(200)
		expect(response.body.results).not.to.be.empty
		this.uuidLote = response.body.results[0].uuid
		return cy.executar_lotes({ caminho: this.uuidLote + '/' })
	}).then((response) => { this.response = response })
})
Then('o detalhe de lote corresponde ao UUID solicitado', function () {
	expect(this.response.status).to.eq(200)
	validarLote(this.response.body)
	expect(this.response.body.uuid).to.eq(this.uuidLote)
})
When('executo {string} em lote inexistente com perfil {string}', function (method, perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes({ method, caminho: inexistente, body: ['PUT', 'PATCH'].includes(method) ? {} : undefined })).then((response) => { this.response = response })
})
Then('lotes retorna status {int}', function (status) {
	expect(this.response.status).to.eq(status)
	if ([401, 403].includes(status)) expect(this.response.body.detail).to.be.a('string').and.not.be.empty
})
When('cadastro lote sem campos obrigatorios com perfil {string}', function (perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes({ method: 'POST', body: {} })).then((response) => { this.response = response })
})
Then('lotes informa os campos obrigatorios', function () {
	expect(this.response.status).to.eq(400)
	for (const campo of ['diretoria_regional', 'tipo_gestao', 'escolas', 'subprefeituras']) expect(this.response.body[campo], campo).to.be.an('array').and.not.be.empty
})
When('consulto lotes com autenticacao {string}', function (acesso) {
	cy.clearCookies()
	return cy.executar_lotes({ token: acesso === 'ausente' ? null : 'token-invalido', qs: { limit: 1 } }).then((response) => { this.response = response })
})
When('consulto meus lotes vinculados com perfil {string}', function (perfil) {
	return autenticar(perfil).then(() => cy.executar_lotes({ caminho: 'meus-lotes-vinculados/' })).then((response) => { this.response = response })
})
Then('meus lotes vinculados retorna lista valida', function () {
	expect(this.response.status).to.eq(200)
	expect(this.response.body.results).to.be.an('array')
	this.response.body.results.forEach((lote) => {
		expect(lote.uuid).to.match(uuidRegex)
		expect(lote.nome).to.be.a('string').and.not.be.empty
	})
})
