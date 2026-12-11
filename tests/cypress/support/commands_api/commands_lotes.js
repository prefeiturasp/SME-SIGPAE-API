/// <reference types='cypress' />
Cypress.Commands.add('executar_lotes', ({ method = 'GET', caminho = '', token = globalThis.token, qs, body } = {}) => {
	return cy.request({
		method, url: Cypress.config('baseUrl') + 'api/lotes/' + caminho,
		qs, body, headers: token ? { Authorization: 'JWT ' + token } : {},
		failOnStatusCode: false, log: false, timeout: 60000,
	})
})
