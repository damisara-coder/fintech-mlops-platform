package com.fintech.customer;

import com.fintech.customer.controller.CustomerController;
import com.fintech.customer.model.Account;
import com.fintech.customer.model.Customer;
import com.fintech.customer.repository.AccountRepository;
import com.fintech.customer.repository.CustomerRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;
import org.mockito.Mockito;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;

import java.math.BigDecimal;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;

class CustomerControllerTest {

    private CustomerRepository customerRepository;
    private AccountRepository accountRepository;
    private CustomerController controller;

    @BeforeEach
    void setUp() {
        customerRepository = Mockito.mock(CustomerRepository.class);
        accountRepository = Mockito.mock(AccountRepository.class);
        controller = new CustomerController(customerRepository, accountRepository);
    }

    @Test
    @DisplayName("Devrait retourner un client existant et ses comptes bancaires")
    void testGetCustomerAndAccounts() {
        Customer c = Customer.builder().id("CUST-10428").firstName("Laila").lastName("Benali").country("FR").build();
        Account acc = Account.builder().id("ACC-5521").customerId("CUST-10428").balance(new BigDecimal("3420.50")).build();

        when(customerRepository.findById("CUST-10428")).thenReturn(Optional.of(c));
        when(accountRepository.findByCustomerId("CUST-10428")).thenReturn(List.of(acc));

        ResponseEntity<Customer> cRes = controller.getCustomer("CUST-10428");
        assertEquals(HttpStatus.OK, cRes.getStatusCode());
        assertEquals("Laila", cRes.getBody().getFirstName());

        ResponseEntity<List<Account>> aRes = controller.getCustomerAccounts("CUST-10428");
        assertEquals(HttpStatus.OK, aRes.getStatusCode());
        assertEquals(1, aRes.getBody().size());
    }

    @Test
    @DisplayName("Devrait retourner 404 pour un client inconnu et enregistrer un nouveau client")
    void testNotFoundAndCreate() {
        when(customerRepository.findById("UNKNOWN")).thenReturn(Optional.empty());
        assertEquals(HttpStatus.NOT_FOUND, controller.getCustomer("UNKNOWN").getStatusCode());

        Customer newCust = Customer.builder().id("CUST-999").firstName("Test").lastName("User").build();
        when(customerRepository.save(any(Customer.class))).thenReturn(newCust);
        ResponseEntity<Customer> created = controller.createCustomer(newCust);
        assertEquals(HttpStatus.OK, created.getStatusCode());
        assertEquals("CUST-999", created.getBody().getId());
    }
}
