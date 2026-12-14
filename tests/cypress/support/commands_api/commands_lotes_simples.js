/// <reference types='cypress' />
Cypress.Commands.add('executar_lotes_simples', ({ method = 'GET', caminho = '', token = globalThis.token, qs, body } = {}) => {
	return cy.request({
		method, url: Cypress.config('baseUrl') + 'api/lotes-simples/' + caminho,
		qs, body, headers: token ? { Authorization: 'JWT ' + token } : {},
		failOnStatusCode: false, log: false, timeout: 60000,
	})
})
