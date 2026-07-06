module.exports = (_output, context) => {
  const vars = context?.vars || {};
  const rowType = String(vars.row_type || '').trim().toLowerCase();
  const target = String(vars.target_language || '').trim().toLowerCase();
  const eligible =
    ['lexical', 'image_lexical'].includes(rowType) &&
    ['english', 'georgian'].includes(target);

  return {
    pass: true,
    score: eligible ? 1 : 0,
    reason: eligible
      ? 'Standalone high-resource-target lexical row uses semantic acceptance threshold'
      : 'Sentence or Mingrelian-target row retains full-fidelity threshold',
  };
};
