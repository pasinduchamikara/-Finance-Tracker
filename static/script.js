fetch("/summary")
.then(res => res.json())
.then(data => {
    document.getElementById("income").innerText = data.income;
    document.getElementById("expense").innerText = data.expense;
    document.getElementById("net").innerText = data.net;

    const ctx = document.getElementById('myChart');

    new Chart(ctx, {
        type: 'pie',
        data: {
            labels: ['Income', 'Expense'],
            datasets: [{
                data: [data.income, data.expense]
            }]
        }
    });
});