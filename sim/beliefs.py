def holds_false_belief(predicted, true_next, predicted_at_least=95, true_below=90):
    return predicted is not None and predicted >= predicted_at_least and true_next < true_below
